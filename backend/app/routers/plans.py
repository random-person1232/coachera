import json
import sqlite3
import threading
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException

from ..database import connect, get_db, touch_plan
from ..deps import assert_plan_owner, get_current_user
from ..schemas import CreatePlanRequest, OutlineRequest, SubmitAnswersRequest
from ..services import deepseek, resource_check, resources, tavily, workspace

router = APIRouter(prefix="/api/plans", tags=["plans"])


def _streak_days(conn: sqlite3.Connection, plan_id: int) -> int:
    """Consecutive days (ending today or yesterday) with ≥1 check-off."""
    rows = conn.execute(
        """SELECT DISTINCT date(completed_at) AS d FROM tasks
           WHERE plan_id = ? AND completed = 1 AND completed_at IS NOT NULL
           ORDER BY d DESC""",
        (plan_id,),
    ).fetchall()
    days = [date.fromisoformat(r["d"]) for r in rows if r["d"]]
    if not days:
        return 0
    today = date.today()
    if days[0] not in (today, today - timedelta(days=1)):
        return 0
    streak, cursor = 1, days[0]
    for d in days[1:]:
        if d == cursor - timedelta(days=1):
            streak += 1
            cursor = d
        else:
            break
    return streak


def _progress(conn: sqlite3.Connection, plan_id: int) -> dict:
    row = conn.execute(
        """SELECT COUNT(*) AS total, COALESCE(SUM(completed), 0) AS done
           FROM tasks WHERE plan_id = ?""",
        (plan_id,),
    ).fetchone()
    return {
        "total_tasks": row["total"],
        "completed_tasks": row["done"],
        "streak_days": _streak_days(conn, plan_id),
    }


def _serialize_plan(conn: sqlite3.Connection, plan: sqlite3.Row) -> dict:
    plan_id = plan["id"]
    questions = [
        {
            "id": q["id"],
            "order_index": q["order_index"],
            "text": q["text"],
            "options": json.loads(q["options_json"]),
            "answer_option": q["answer_option"],
            "answer_text": q["answer_text"],
        }
        for q in conn.execute(
            "SELECT * FROM questions WHERE plan_id = ? ORDER BY order_index",
            (plan_id,),
        ).fetchall()
    ]
    weeks = []
    for w in conn.execute(
        "SELECT * FROM weeks WHERE plan_id = ? ORDER BY week_number", (plan_id,)
    ).fetchall():
        tasks = [
            {
                "id": t["id"],
                "title": t["title"],
                "description": t["description"],
                "kind": t["kind"],
                "day_index": t["day_index"] if t["day_index"] is not None else 0,
                "resource_url": t["resource_url"],
                "estimated_minutes": t["estimated_minutes"],
                "completed": bool(t["completed"]),
                "completed_at": t["completed_at"],
            }
            for t in conn.execute(
                """SELECT * FROM tasks WHERE week_id = ?
                   ORDER BY COALESCE(day_index, 0), order_index""",
                (w["id"],),
            ).fetchall()
        ]
        weeks.append(
            {
                "id": w["id"],
                "week_number": w["week_number"],
                "theme": w["theme"],
                "summary": w["summary"],
                "rest_days": workspace.rest_days_of(w),
                "tasks": tasks,
            }
        )
    return {
        "id": plan_id,
        "goal": plan["goal"],
        "template": plan["template"],
        "status": plan["status"],
        "title": plan["title"],
        "summary": plan["summary"],
        "total_weeks": plan["total_weeks"],
        "error": plan["error"],
        "created_at": plan["created_at"],
        "updated_at": plan["updated_at"],
        "glossary": workspace.public_glossary(plan_id),
        "questions": questions,
        "weeks": weeks,
        "progress": _progress(conn, plan_id),
    }


def _qa_pairs(conn: sqlite3.Connection, plan_id: int) -> list[tuple[str, str]]:
    questions = conn.execute(
        "SELECT * FROM questions WHERE plan_id = ? ORDER BY order_index",
        (plan_id,),
    ).fetchall()
    pairs = []
    for q in questions:
        answer = q["answer_text"] or q["answer_option"]
        if answer:
            pairs.append((q["text"], answer))
    return pairs


def _dump_scope(scope) -> str | None:
    """Serialize a scope card for the weeks table; None when there is nothing
    worth storing (downstream treats a missing card as 'guard off')."""
    if isinstance(scope, dict) and any(scope.get(k) for k in ("covers", "excludes", "aliases")):
        return json.dumps(scope, ensure_ascii=False)
    return None


def _load_scope(raw) -> dict | None:
    try:
        scope = json.loads(raw) if raw else None
    except (ValueError, TypeError):
        return None
    return scope if isinstance(scope, dict) else None


def _replace_weeks_with_themes(
    conn: sqlite3.Connection, plan_id: int, weeks: list[dict]
) -> None:
    """Reset the plan's weeks to a bare outline: themes plus their scope cards
    ({covers, excludes, aliases} — what keeps each week's materials on-topic
    later), no tasks. Each week is ``{"theme": str, "scope": dict | None}``."""
    conn.execute("DELETE FROM weeks WHERE plan_id = ?", (plan_id,))
    for i, w in enumerate(weeks, start=1):
        conn.execute(
            "INSERT INTO weeks (plan_id, week_number, theme, scope_json) VALUES (?, ?, ?, ?)",
            (plan_id, i, w["theme"], _dump_scope(w.get("scope"))),
        )


def _seed_questions(conn: sqlite3.Connection, plan_id: int, goal: str) -> None:
    """Insert the fixed intake questions for a plan. Deterministic and instant —
    no model call — so a new plan lands straight on 'onboarding' with its
    questions already in place (no 'preparing' step)."""
    for i, q in enumerate(deepseek.generate_questions(goal)):
        conn.execute(
            "INSERT INTO questions (plan_id, order_index, text, options_json) VALUES (?, ?, ?, ?)",
            (plan_id, i, q["text"], json.dumps(q["options"], ensure_ascii=False)),
        )


def _generate_outline_job(plan_id: int) -> None:
    """Sketch the week-by-week outline the learner will edit before the full
    plan is built. Seeds NOTES.md from the intake answers."""
    conn = connect()
    try:
        plan = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
        qa_pairs = _qa_pairs(conn, plan_id)
        # seed the coach's per-plan notes from the answers (best-effort)
        try:
            workspace.seed_notes(plan_id, plan["goal"], qa_pairs)
        except Exception:
            pass
        notes = workspace.read_notes(plan_id)

        # Ground the DECOMPOSITION itself: one structure-targeted search on how
        # the domain really divides up, so weekly themes are distinct slices of
        # the subject, not the model's generic learning-arc default. Best-effort.
        try:
            research = resources.research_taxonomy(plan["goal"])
        except Exception:
            research = None
        outline = deepseek.generate_outline(
            plan["goal"], qa_pairs, notes=notes, research=research
        )

        _replace_weeks_with_themes(conn, plan_id, outline["weeks"])
        conn.execute(
            """UPDATE plans SET status = 'outline', error = NULL, title = ?,
               summary = ?, total_weeks = ?, updated_at = datetime('now')
               WHERE id = ?""",
            (
                outline.get("title") or plan["goal"],
                outline.get("summary"),
                len(outline["weeks"]),
                plan_id,
            ),
        )
        conn.commit()
    except Exception as exc:
        conn.rollback()
        conn.execute(
            "UPDATE plans SET status = 'failed', error = ? WHERE id = ?",
            (str(exc), plan_id),
        )
        conn.commit()
    finally:
        conn.close()


def _safe_int(value):
    """Tolerant int parse (handles "45", "45 min" -> None, 45.0 -> 45)."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def _persist_full_plan(
    conn: sqlite3.Connection, plan_id: int, weeks_data: list[dict]
) -> tuple[list[dict], int]:
    """Replace the plan's weeks/tasks with the fully generated day-by-day sheet.
    Returns (per-week link list for RESOURCES.md, total task count)."""
    conn.execute("DELETE FROM weeks WHERE plan_id = ?", (plan_id,))
    resource_weeks: list[dict] = []
    total_tasks = 0
    for wi, w in enumerate(weeks_data, start=1):
        cur = conn.execute(
            """INSERT INTO weeks (plan_id, week_number, theme, summary,
               rest_days_json, scope_json)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (
                plan_id,
                wi,
                str(w.get("theme", "Untitled week")),
                w.get("summary"),
                workspace.dump_rest_days(w.get("rest_days")),
                _dump_scope(w.get("scope")),
            ),
        )
        week_id = cur.lastrowid
        links: list[dict] = []
        order = 0
        for day, t in resources.iter_week_tasks(w):
            kind = t.get("kind", "study")
            if kind not in ("study", "practice", "project", "resource"):
                kind = "study"
            resource_url = t.get("resource_url") or None
            conn.execute(
                """INSERT INTO tasks (week_id, plan_id, order_index, title,
                   description, kind, resource_url, estimated_minutes, day_index)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    week_id,
                    plan_id,
                    order,
                    str(t.get("title", "Task")),
                    t.get("description"),
                    kind,
                    resource_url,
                    _safe_int(t.get("estimated_minutes")),
                    day,
                ),
            )
            order += 1
            total_tasks += 1
            if resource_url:
                links.append(
                    {
                        "title": str(t.get("title", "")).strip(),
                        "url": resource_url,
                        "note": str(t.get("description", "") or "").strip(),
                    }
                )
        resource_weeks.append(
            {"week_number": wi, "theme": str(w.get("theme", "")), "links": links}
        )
    return resource_weeks, total_tasks


def _generate_plan_job(plan_id: int) -> None:
    conn = connect()
    try:
        plan = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
        qa_pairs = _qa_pairs(conn, plan_id)
        # the approved (and learner-edited) outline = the current week themes
        outline = [
            {
                "week_number": w["week_number"],
                "theme": w["theme"],
                "scope": _load_scope(w["scope_json"]),
            }
            for w in conn.execute(
                "SELECT week_number, theme, scope_json FROM weeks WHERE plan_id = ? ORDER BY week_number",
                (plan_id,),
            ).fetchall()
        ]
        # Themes the learner renamed or added in the outline editor arrive here
        # without a scope card. ONE cheap batched call fills the gaps (in this
        # background job, never on the finalize request path). Best-effort: a
        # week without a card just runs with the scope guards off.
        missing = [o for o in outline if not o["scope"]]
        if missing:
            try:
                cards = deepseek.scope_cards_for_themes(
                    plan["goal"], [o["theme"] for o in missing]
                )
                for o, card in zip(missing, cards):
                    if any(card.values()):
                        o["scope"] = card
            except Exception:
                pass
        notes = workspace.read_notes(plan_id)

        # Research the topic on the live web BEFORE writing the plan, so the
        # model designs it from a real, current understanding instead of memory
        # (teach: "never trust your parametric knowledge"). Best-effort.
        try:
            research = resources.research_topic(plan["goal"])
        except Exception:
            research = None

        data = deepseek.generate_plan(
            plan["goal"], qa_pairs, outline, notes=notes, research=research
        )

        # Align the result to the APPROVED outline: exactly len(outline) weeks,
        # each carrying the learner-approved theme (the model fleshes out content
        # but must not rename, add, or drop the weeks the learner signed off on).
        # The scope card rides along so resource grounding can hold each week's
        # materials to it. Extra generated weeks are dropped; missing ones become
        # empty weeks.
        gen_weeks = data.get("weeks") or []
        aligned: list[dict] = []
        for i, o in enumerate(outline):
            w = gen_weeks[i] if i < len(gen_weeks) and isinstance(gen_weeks[i], dict) else {}
            w = {**w, "theme": o["theme"], "scope": o.get("scope")}
            aligned.append(w)

        # Ground each linked task against the live web (best-effort). The
        # generator only FLAGS which tasks want a link (with a best-guess URL);
        # grounding replaces every flag with a real, web-verified page or drops
        # it. If grounding fails wholesale, we must not ship the raw guesses —
        # reliability over coverage — so null any link that wasn't verified.
        grounding = {"weeks": aligned}
        try:
            if tavily.available():
                resources.enrich_plan_resources(grounding, topic=plan["goal"])
            else:
                resource_check.vet_plan_resources(grounding, topic=plan["goal"])
        except Exception:
            for t in resources.iter_tasks(grounding):
                if t.get("resource_url"):
                    t["resource_url"] = None

        resource_weeks, total_tasks = _persist_full_plan(conn, plan_id, aligned)
        if total_tasks == 0:
            # a plan with no tasks is a generation failure, not a success — fail
            # loudly (rolls back, keeps the outline) instead of going active empty.
            raise RuntimeError("Generated plan contained no tasks")
        conn.execute(
            """UPDATE plans SET status = 'active', error = NULL, title = ?,
               summary = ?, total_weeks = ?, updated_at = datetime('now')
               WHERE id = ?""",
            (
                data.get("title") or plan["title"] or plan["goal"],
                data.get("summary") or plan["summary"],
                len(aligned),
                plan_id,
            ),
        )
        conn.commit()

        # Seed the workspace files from the generated plan (best-effort).
        try:
            workspace.seed_glossary(plan_id, data.get("glossary") or [])
        except Exception:
            pass
        try:
            workspace.seed_resources(plan_id, plan["goal"], resource_weeks)
        except Exception:
            pass
    except Exception as exc:
        conn.rollback()
        conn.execute(
            "UPDATE plans SET status = 'failed', error = ? WHERE id = ?",
            (str(exc), plan_id),
        )
        conn.commit()
    finally:
        conn.close()


@router.post("")
def create_plan(
    body: CreatePlanRequest,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    if body.template != "weekly":
        raise HTTPException(400, "Only the 'weekly' template is available right now")
    goal = body.goal.strip()
    cur = conn.execute(
        "INSERT INTO plans (user_id, goal, template, status) VALUES (?, ?, ?, 'onboarding')",
        (user["id"], goal, body.template),
    )
    plan_id = cur.lastrowid
    _seed_questions(conn, plan_id, goal)
    conn.commit()
    return {"id": plan_id, "status": "onboarding"}


@router.get("")
def list_plans(
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    plans = conn.execute(
        "SELECT * FROM plans WHERE user_id = ? ORDER BY updated_at DESC",
        (user["id"],),
    ).fetchall()
    return [
        {
            "id": p["id"],
            "goal": p["goal"],
            "title": p["title"],
            "status": p["status"],
            "total_weeks": p["total_weeks"],
            "created_at": p["created_at"],
            "updated_at": p["updated_at"],
            "progress": _progress(conn, p["id"]),
        }
        for p in plans
    ]


@router.get("/{plan_id}")
def get_plan(
    plan_id: int,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    plan = assert_plan_owner(conn, plan_id, user["id"])
    return _serialize_plan(conn, plan)


@router.delete("/{plan_id}")
def delete_plan(
    plan_id: int,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    assert_plan_owner(conn, plan_id, user["id"])
    conn.execute("DELETE FROM plans WHERE id = ?", (plan_id,))
    return {"ok": True}


@router.post("/{plan_id}/answers")
def submit_answers(
    plan_id: int,
    body: SubmitAnswersRequest,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    plan = assert_plan_owner(conn, plan_id, user["id"])
    # Only from the answering screen. Failed-state recovery goes through /retry,
    # which branches by stage and never discards an already-edited outline.
    if plan["status"] != "onboarding":
        raise HTTPException(409, f"Plan is not awaiting answers (status: {plan['status']})")
    for item in body.answers:
        conn.execute(
            "UPDATE questions SET answer_option = ?, answer_text = ? WHERE id = ? AND plan_id = ?",
            (item.option, item.other_text, item.question_id, plan_id),
        )
    conn.execute(
        "UPDATE plans SET status = 'outlining', error = NULL WHERE id = ?",
        (plan_id,),
    )
    touch_plan(conn, plan_id)
    conn.commit()
    threading.Thread(
        target=_generate_outline_job, args=(plan_id,), daemon=True
    ).start()
    return {"ok": True, "status": "outlining"}


@router.post("/{plan_id}/outline")
def finalize_outline(
    plan_id: int,
    body: OutlineRequest,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    """The learner finished editing the week-topic outline. Persist the final
    themes and kick off full plan generation."""
    plan = assert_plan_owner(conn, plan_id, user["id"])
    if plan["status"] != "outline":
        raise HTTPException(409, f"Plan is not awaiting an outline (status: {plan['status']})")
    themes = [w.theme.strip() for w in body.weeks if w.theme.strip()]
    if not themes:
        raise HTTPException(400, "The outline needs at least one week.")
    # A theme the learner kept keeps its scope card; renamed or new themes get
    # theirs in the background generation job (never on this request path).
    stored = {
        (r["theme"] or "").strip().casefold(): _load_scope(r["scope_json"])
        for r in conn.execute(
            "SELECT theme, scope_json FROM weeks WHERE plan_id = ?", (plan_id,)
        ).fetchall()
    }
    _replace_weeks_with_themes(
        conn,
        plan_id,
        [{"theme": t, "scope": stored.get(t.casefold())} for t in themes],
    )
    conn.execute(
        """UPDATE plans SET status = 'generating', error = NULL,
           total_weeks = ?, updated_at = datetime('now') WHERE id = ?""",
        (len(themes), plan_id),
    )
    conn.commit()
    threading.Thread(target=_generate_plan_job, args=(plan_id,), daemon=True).start()
    return {"ok": True, "status": "generating"}


@router.post("/{plan_id}/retry")
def retry_failed(
    plan_id: int,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    """Re-run whichever generation step failed."""
    plan = assert_plan_owner(conn, plan_id, user["id"])
    if plan["status"] != "failed":
        raise HTTPException(409, "Plan has not failed")
    has_questions = conn.execute(
        "SELECT COUNT(*) AS n FROM questions WHERE plan_id = ?", (plan_id,)
    ).fetchone()["n"]
    has_weeks = conn.execute(
        "SELECT COUNT(*) AS n FROM weeks WHERE plan_id = ?", (plan_id,)
    ).fetchone()["n"]
    if not has_questions:
        _seed_questions(conn, plan_id, plan["goal"])
        conn.execute(
            "UPDATE plans SET status = 'onboarding', error = NULL WHERE id = ?",
            (plan_id,),
        )
        conn.commit()
        return {"ok": True, "status": "onboarding"}
    if not has_weeks:
        conn.execute(
            "UPDATE plans SET status = 'outlining', error = NULL WHERE id = ?",
            (plan_id,),
        )
        conn.commit()
        threading.Thread(
            target=_generate_outline_job, args=(plan_id,), daemon=True
        ).start()
        return {"ok": True, "status": "outlining"}
    conn.execute(
        "UPDATE plans SET status = 'generating', error = NULL WHERE id = ?",
        (plan_id,),
    )
    conn.commit()
    threading.Thread(target=_generate_plan_job, args=(plan_id,), daemon=True).start()
    return {"ok": True, "status": "generating"}
