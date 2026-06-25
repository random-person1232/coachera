import json
import sqlite3
import threading
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException

from ..database import connect, get_db, touch_plan
from ..deps import assert_plan_owner, get_current_user
from ..schemas import CreatePlanRequest, SubmitAnswersRequest
from ..services import deepseek, resource_check, resources, tavily
from ..services.plan_tools import (
    clean_resources,
    communities_of,
    glossary_terms,
    learning_records,
    mission_of,
    resources_of,
)
from ..services.profile import read_profile, update_profile_async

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
                "resource_url": t["resource_url"],
                "resources": resources_of(t),
                "estimated_minutes": t["estimated_minutes"],
                "completed": bool(t["completed"]),
                "completed_at": t["completed_at"],
            }
            for t in conn.execute(
                "SELECT * FROM tasks WHERE week_id = ? ORDER BY order_index",
                (w["id"],),
            ).fetchall()
        ]
        weeks.append(
            {
                "id": w["id"],
                "week_number": w["week_number"],
                "theme": w["theme"],
                "summary": w["summary"],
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
        "mission": mission_of(plan),
        "communities": communities_of(plan),
        "learning_records": learning_records(conn, plan_id),
        "glossary": glossary_terms(conn, plan_id),
        "questions": questions,
        "weeks": weeks,
        "progress": _progress(conn, plan_id),
    }


def _generate_questions_job(plan_id: int, goal: str, user_id: int) -> None:
    conn = connect()
    try:
        questions = deepseek.generate_questions(goal, profile=read_profile(user_id))
        for i, q in enumerate(questions):
            conn.execute(
                "INSERT INTO questions (plan_id, order_index, text, options_json) VALUES (?, ?, ?, ?)",
                (plan_id, i, q["text"], json.dumps(q["options"], ensure_ascii=False)),
            )
        conn.execute(
            "UPDATE plans SET status = 'onboarding', error = NULL WHERE id = ?",
            (plan_id,),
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


def _generate_plan_job(plan_id: int, user_id: int) -> None:
    conn = connect()
    try:
        plan = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
        questions = conn.execute(
            "SELECT * FROM questions WHERE plan_id = ? ORDER BY order_index",
            (plan_id,),
        ).fetchall()
        qa_pairs = []
        for q in questions:
            answer = q["answer_text"] or q["answer_option"]
            if answer:
                qa_pairs.append((q["text"], answer))

        prof = read_profile(user_id)
        # Distill the mission first — it grounds the whole plan. Best-effort:
        # if it fails, the plan still generates (just less sharply targeted).
        try:
            mission = deepseek.synthesize_mission(plan["goal"], qa_pairs, profile=prof)
        except Exception:
            mission = None

        # Research the topic on the live web BEFORE writing the plan, so the
        # model designs it from a real, current understanding instead of memory
        # (teach: "never trust your parametric knowledge"). Best-effort: empty
        # when Tavily is unavailable, and the plan still generates.
        try:
            research = resources.research_topic(plan["goal"], mission)
        except Exception:
            research = None

        data = deepseek.generate_plan(
            plan["goal"], qa_pairs, profile=prof, mission=mission, research=research
        )

        # Attach real, curated learning materials to each learning task: one web
        # search per task, then DeepSeek picks the best 2-5 videos/articles from
        # the actual page text (teach's RESOURCES.md). When Tavily isn't
        # configured, fall back to the keyless link-checker, which still grounds
        # each single resource_url against the live web. Best-effort throughout —
        # never blocks plan creation.
        try:
            if tavily.available():
                resources.enrich_plan_resources(data, topic=plan["goal"])
            else:
                resource_check.vet_plan_resources(data, topic=plan["goal"])
        except Exception:
            pass

        conn.execute("DELETE FROM weeks WHERE plan_id = ?", (plan_id,))
        for w in data["weeks"]:
            cur = conn.execute(
                "INSERT INTO weeks (plan_id, week_number, theme, summary) VALUES (?, ?, ?, ?)",
                (
                    plan_id,
                    int(w.get("week_number", 0) or 0),
                    str(w.get("theme", "Untitled week")),
                    w.get("summary"),
                ),
            )
            week_id = cur.lastrowid
            for i, t in enumerate(w.get("tasks", [])):
                kind = t.get("kind", "study")
                if kind not in ("study", "practice", "project", "resource"):
                    kind = "study"
                est = t.get("estimated_minutes")
                cleaned_resources = clean_resources(t.get("resources"))
                conn.execute(
                    """INSERT INTO tasks (week_id, plan_id, order_index, title,
                       description, kind, resource_url, estimated_minutes,
                       resources_json)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        week_id,
                        plan_id,
                        i,
                        str(t.get("title", "Task")),
                        t.get("description"),
                        kind,
                        t.get("resource_url") or None,
                        int(est) if est else None,
                        json.dumps(cleaned_resources, ensure_ascii=False)
                        if cleaned_resources
                        else None,
                    ),
                )
        communities = [
            c
            for c in (data.get("communities") or [])
            if isinstance(c, dict) and str(c.get("name", "")).strip()
        ]
        conn.execute(
            """UPDATE plans SET status = 'active', error = NULL, title = ?,
               summary = ?, total_weeks = ?, communities_json = ?,
               mission_why = ?, mission_success_json = ?,
               mission_constraints = ?, mission_out_of_scope = ?,
               updated_at = datetime('now')
               WHERE id = ?""",
            (
                data.get("title") or plan["goal"],
                data.get("summary"),
                len(data["weeks"]),
                json.dumps(communities, ensure_ascii=False),
                (mission or {}).get("why"),
                json.dumps((mission or {}).get("success") or [], ensure_ascii=False)
                if mission
                else None,
                (mission or {}).get("constraints") or None,
                (mission or {}).get("out_of_scope") or None,
                plan_id,
            ),
        )
        conn.commit()
        # the mission + intake answers say a lot about the learner — fold them in
        qa_text = "\n".join(f"{q} → {a}" for q, a in qa_pairs)
        excerpt = f"Started a new plan for the goal “{plan['goal']}”."
        if mission and mission.get("why"):
            excerpt += f"\nMission (why it matters): {mission['why']}"
        excerpt += f"\nIntake answers:\n{qa_text}"
        update_profile_async(user_id, excerpt, "new plan intake")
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
    cur = conn.execute(
        "INSERT INTO plans (user_id, goal, template, status) VALUES (?, ?, ?, 'preparing')",
        (user["id"], body.goal.strip(), body.template),
    )
    plan_id = cur.lastrowid
    conn.commit()
    threading.Thread(
        target=_generate_questions_job,
        args=(plan_id, body.goal.strip(), user["id"]),
        daemon=True,
    ).start()
    return {"id": plan_id, "status": "preparing"}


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
    if plan["status"] not in ("onboarding", "failed"):
        raise HTTPException(409, f"Plan is not awaiting answers (status: {plan['status']})")
    for item in body.answers:
        conn.execute(
            "UPDATE questions SET answer_option = ?, answer_text = ? WHERE id = ? AND plan_id = ?",
            (item.option, item.other_text, item.question_id, plan_id),
        )
    conn.execute(
        "UPDATE plans SET status = 'generating', error = NULL WHERE id = ?",
        (plan_id,),
    )
    touch_plan(conn, plan_id)
    conn.commit()
    threading.Thread(
        target=_generate_plan_job, args=(plan_id, user["id"]), daemon=True
    ).start()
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
    if not has_questions:
        conn.execute(
            "UPDATE plans SET status = 'preparing', error = NULL WHERE id = ?",
            (plan_id,),
        )
        conn.commit()
        threading.Thread(
            target=_generate_questions_job,
            args=(plan_id, plan["goal"], user["id"]),
            daemon=True,
        ).start()
        return {"ok": True, "status": "preparing"}
    conn.execute(
        "UPDATE plans SET status = 'generating', error = NULL WHERE id = ?",
        (plan_id,),
    )
    conn.commit()
    threading.Thread(
        target=_generate_plan_job, args=(plan_id, user["id"]), daemon=True
    ).start()
    return {"ok": True, "status": "generating"}
