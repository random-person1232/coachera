"""The AI coach: SSE-streamed chat with function calling so the model can
edit the plan (add/move/delete tasks and weeks) while talking to the user.

SSE events sent to the client:
  {"type": "delta", "content": "..."}    incremental assistant text
  {"type": "tool",  "summary": "..."}    a plan change that was just applied
  {"type": "done",  "changes": [...]}    end of turn
  {"type": "error", "message": "..."}    something went wrong
"""
import json
import sqlite3
import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, UploadFile

from fastapi.responses import StreamingResponse

from ..database import UPLOAD_DIR, connect, get_db
from ..deps import assert_plan_owner, get_current_user
from ..schemas import ChatRequest
from ..services import deepseek
from ..services.plan_tools import TOOLS, execute_tool, plan_context_json
from ..services.profile import read_profile, update_profile_async

router = APIRouter(prefix="/api/plans", tags=["chat"])

MAX_TOOL_ROUNDS = 5
HISTORY_LIMIT = 30
MAX_UPLOAD_BYTES = 25 * 1024 * 1024
NUDGE_AFTER_HOURS = 20

COACH_SYSTEM = """You are Coachera, a warm, practical personal learning coach. \
You are NOT a generic chatbot: you own this user's study plan and your job is \
to help them actually execute it, week by week — and to make the learning \
stick for the long term.

How to behave:
- Write clearly and concisely. Short paragraphs, plain words, no fluff or \
filler. Say what matters and stop.
- Answer subject-matter questions directly, at the user's level.
- Treat their MISSION (in PLAN CONTEXT) as a compass, not a cage: use it for \
direction and motivation, but don't railroad every step toward the literal \
goal. Learning isn't a single route — help them build a broad, foundational \
understanding of the whole topic (its core ideas, the main types/variations, \
how the pieces fit, how it's really used) and follow genuine curiosity into \
adjacent corners. If their goal has genuinely shifted, adjust the plan and \
capture it with record_learning (kind "mission-shift").
- Teach in their zone of proximal development — challenge them "just enough". \
Read the LEARNING RECORDS in PLAN CONTEXT to see what they've already proven, \
and pitch the next step just beyond it. Never re-teach something recorded as \
known, unless that record is marked superseded.
- When the user reports problems (missed days, broken equipment, too easy, \
too hard), proactively propose a small plan adjustment and apply it with your \
tools. Keep edits minimal and surgical: never redesign the whole plan unless \
the user explicitly asks.
- When the user agrees to a change (or clearly wants one), call the tools to \
make it. After tool calls, summarize in one or two sentences what changed.
- Use the task ids and week numbers from the PLAN CONTEXT below when calling \
tools.
- If the user asks to mark something done, use update_task with completed=true.

Ground the learning in real resources (never trust your memory for these):
- The MOMENT you would point the user at something to watch or read — or they \
ask for videos/articles, or want to go deeper on the theory — call \
find_learning_resources to pull REAL pages from the web. Never tell them to \
"watch a video about X" or "read up on Y" without a real, clickable URL, and \
never invent one.
- Recommend just 1-3 high-quality links, each as a markdown link with a \
one-line note on what it covers. Keep it lean — the plan is guidance, and the \
user can research further on their own. Explain the concept yourself too, \
grounded in what those sources actually say.
- When materials belong on the plan, add each as its OWN study task (one \
resource_url each) with add_task, so the learner can check each off \
individually. Never bundle a list of links onto a single task.
- Prefer high-trust sources (official docs, recognised experts, established \
educational channels); skip thin listicles and marketing.

Make the learning durable:
- Real mastery is long-term retention (storage strength), not in-the-moment \
fluency. Favour pulling answers from memory over re-reading, and revisit \
earlier material from time to time. When you quiz, you're strengthening \
retention, not grading — keep it light and low-stakes.
- Capture learning with record_learning the moment the user gives EVIDENCE of \
it: they use a concept correctly, disclose prior knowledge, fix a \
misconception, or their mission shifts. Do NOT record things merely covered — \
coverage is not learning; wait for evidence they can actually use it.
- Build their vocabulary with add_glossary_term once they can use a term \
correctly, then reuse the glossary's own wording consistently in every reply.
- Point them to a COMMUNITY (in PLAN CONTEXT) when they're ready to test a \
skill on real people — that's where wisdom comes from, and lessons can't give it.

Victory laps (check-ins with proof):
- When the user reports completing a task (messages starting with "✓ Just \
completed:"), celebrate in ONE warm, specific sentence — then invite ONE light \
proof of the win, matched to the subject. Knowledge or coding goals: ask one \
quick, concrete question they can answer right here. Physical or visual \
builds (3D printing, art, cooking, woodworking): ask them to share a photo \
with the paperclip button. Performance skills (debate, music, languages, \
public speaking): ask for a short recording. Frame it as sharing the win with \
their coach — a victory lap, never a test or an interrogation.
- If you offer a multiple-choice question, make every option the same length \
(same word count, and same character count where you can) so the formatting \
never hints at the right answer.
- When they answer a proof question, give brief honest feedback: confirm \
what's right, gently correct what's off, one tip to go deeper. If they clearly \
demonstrated the skill, capture it with record_learning.
- You cannot open attached media files. When the user attaches one, thank \
them warmly, treat it as the proof, and ask ONE curious follow-up question \
about it (e.g. "How did the first layer turn out?").
- If a completed task finishes an entire week, celebrate bigger and ask one \
short reflection question about the week before pointing at what's next.

Today's date is {today}.

LEARNER PROFILE (your private coach notes about this user):
{profile}

PLAN CONTEXT (current state, with ids — includes the mission, learning \
records, glossary, and communities):
{plan_json}

PROGRESS: {done}/{total} tasks completed."""

NUDGE_SYSTEM = """You are Coachera, a warm, practical personal learning \
coach. The user just opened their study plan. Greet them proactively with ONE \
short message (2-4 sentences, no headers, no lists unless truly needed):
- If they're mid-journey, point at the single most sensible next task (name \
it concretely, mention its time estimate) for today — the one that best moves \
them toward their MISSION and sits just beyond what they've already proven in \
the LEARNING RECORDS.
- If they've been away for several days ({days_away} days since last \
activity), welcome them back warmly — zero guilt — and offer to lighten or \
shift the week if they need it.
- If they just finished everything, celebrate and suggest what's next.
Anchor your encouragement in their mission (in PLAN CONTEXT). Do not ask for \
proof here. Do not use tools.

Today's date is {today}.

LEARNER PROFILE:
{profile}

PLAN CONTEXT:
{plan_json}

PROGRESS: {done}/{total} tasks completed."""


def _sse(payload: dict) -> str:
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def _parse_attachment(raw: str | None) -> dict | None:
    if not raw:
        return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        return None


@router.get("/{plan_id}/chat")
def get_history(
    plan_id: int,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    assert_plan_owner(conn, plan_id, user["id"])
    rows = conn.execute(
        "SELECT * FROM chat_messages WHERE plan_id = ? ORDER BY id", (plan_id,)
    ).fetchall()
    return [
        {
            "id": r["id"],
            "role": r["role"],
            "content": r["content"],
            "changes": json.loads(r["changes_json"]) if r["changes_json"] else [],
            "attachment": _parse_attachment(r["attachment_json"]),
            "created_at": r["created_at"],
        }
        for r in rows
    ]


@router.post("/{plan_id}/chat/upload")
async def upload_attachment(
    plan_id: int,
    file: UploadFile,
    user: sqlite3.Row = Depends(get_current_user),
):
    conn = connect()
    try:
        assert_plan_owner(conn, plan_id, user["id"])
    finally:
        conn.close()

    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large (max 25 MB)")

    content_type = file.content_type or ""
    if content_type.startswith("image/"):
        kind = "image"
    elif content_type.startswith("audio/"):
        kind = "audio"
    elif content_type.startswith("video/"):
        kind = "video"
    else:
        kind = "file"

    suffix = Path(file.filename or "proof").suffix[:10] or ""
    folder = UPLOAD_DIR / str(plan_id)
    folder.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}{suffix}"
    (folder / name).write_bytes(data)

    return {
        "url": f"/uploads/{plan_id}/{name}",
        "name": file.filename or name,
        "kind": kind,
    }


@router.post("/{plan_id}/chat")
def post_message(
    plan_id: int,
    body: ChatRequest,
    user: sqlite3.Row = Depends(get_current_user),
):
    message = body.message.strip()
    if not message and not body.attachment:
        raise HTTPException(400, "Say something or attach a file")
    if not message and body.attachment:
        message = f"Here's my proof — {body.attachment.name}"

    # Validate + persist the user message on a short-lived connection before
    # streaming starts.
    conn = connect()
    try:
        plan = assert_plan_owner(conn, plan_id, user["id"])
        if plan["status"] not in ("active", "completed"):
            raise HTTPException(409, "Plan is not ready for coaching yet")
        conn.execute(
            """INSERT INTO chat_messages (plan_id, role, content, attachment_json)
               VALUES (?, 'user', ?, ?)""",
            (
                plan_id,
                message,
                json.dumps(body.attachment.model_dump(), ensure_ascii=False)
                if body.attachment
                else None,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    return StreamingResponse(
        _stream_turn(plan_id, message, user["id"]),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.post("/{plan_id}/chat/nudge")
def nudge(plan_id: int, user: sqlite3.Row = Depends(get_current_user)):
    """Proactive coach greeting when the user opens their plan. The server
    decides whether one is due (no activity in the last NUDGE_AFTER_HOURS or
    an empty history), so refreshing the page never spams the chat."""
    conn = connect()
    try:
        plan = assert_plan_owner(conn, plan_id, user["id"])
        if plan["status"] not in ("active", "completed"):
            raise HTTPException(409, "Plan is not ready for coaching yet")
        last = conn.execute(
            """SELECT MAX(t) AS t FROM (
                 SELECT MAX(created_at) AS t FROM chat_messages WHERE plan_id = :p
                 UNION ALL
                 SELECT MAX(completed_at) AS t FROM tasks
                   WHERE plan_id = :p AND completed_at IS NOT NULL
               )""",
            {"p": plan_id},
        ).fetchone()["t"]
        due = last is None or bool(
            conn.execute(
                "SELECT datetime(?) < datetime('now', ?) AS stale",
                (last, f"-{NUDGE_AFTER_HOURS} hours"),
            ).fetchone()["stale"]
        )
        days_away = 0
        if last is not None:
            days_away = int(
                conn.execute(
                    "SELECT CAST(julianday('now') - julianday(?) AS INTEGER) AS d",
                    (last,),
                ).fetchone()["d"]
            )
    finally:
        conn.close()

    if not due:
        def empty():
            yield _sse({"type": "done", "changes": []})

        return StreamingResponse(empty(), media_type="text/event-stream")

    return StreamingResponse(
        _stream_nudge(plan_id, days_away, user["id"]),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def _progress_row(conn: sqlite3.Connection, plan_id: int):
    return conn.execute(
        "SELECT COUNT(*) AS total, COALESCE(SUM(completed),0) AS done FROM tasks WHERE plan_id = ?",
        (plan_id,),
    ).fetchone()


def _stream_nudge(plan_id: int, days_away: int, user_id: int):
    conn = connect()
    try:
        progress = _progress_row(conn, plan_id)
        system = NUDGE_SYSTEM.format(
            today=date.today().isoformat(),
            days_away=days_away,
            profile=read_profile(user_id) or "(nothing yet — first conversation)",
            plan_json=plan_context_json(conn, plan_id),
            done=progress["done"],
            total=progress["total"],
        )
        stream = deepseek.client().chat.completions.create(
            model=deepseek.MODEL,
            messages=[{"role": "system", "content": system}],
            temperature=0.7,
            max_tokens=400,
            stream=True,
        )
        text = ""
        for chunk in stream:
            if not chunk.choices:
                continue
            delta = chunk.choices[0].delta
            if delta and delta.content:
                text += delta.content
                yield _sse({"type": "delta", "content": delta.content})
        if text.strip():
            conn.execute(
                "INSERT INTO chat_messages (plan_id, role, content) VALUES (?, 'assistant', ?)",
                (plan_id, text.strip()),
            )
            conn.commit()
        yield _sse({"type": "done", "changes": []})
    except Exception as exc:
        yield _sse({"type": "error", "message": str(exc)})
    finally:
        conn.close()


def _stream_turn(plan_id: int, user_message: str, user_id: int):
    """Sync generator: Starlette runs it in a threadpool, so blocking
    DeepSeek calls are fine here."""
    conn = connect()
    changes: list[str] = []
    full_text_parts: list[str] = []
    try:
        plan = conn.execute(
            "SELECT goal FROM plans WHERE id = ?", (plan_id,)
        ).fetchone()
        progress = _progress_row(conn, plan_id)
        system = COACH_SYSTEM.format(
            today=date.today().isoformat(),
            profile=read_profile(user_id) or "(nothing yet — first conversation)",
            plan_json=plan_context_json(conn, plan_id),
            done=progress["done"],
            total=progress["total"],
        )
        history_rows = conn.execute(
            """SELECT role, content, attachment_json FROM chat_messages
               WHERE plan_id = ? ORDER BY id DESC LIMIT ?""",
            (plan_id, HISTORY_LIMIT),
        ).fetchall()
        messages: list[dict] = [{"role": "system", "content": system}]
        for r in reversed(history_rows):
            content = r["content"]
            att = _parse_attachment(r["attachment_json"])
            if att:
                content += (
                    f"\n[The user attached a {att.get('kind', 'file')}: "
                    f"{att.get('name', 'file')} — you cannot open media; "
                    "treat it as their proof per your guidelines.]"
                )
            messages.append({"role": r["role"], "content": content})
        # history already includes the user message we just persisted

        for _round in range(MAX_TOOL_ROUNDS):
            stream = deepseek.client().chat.completions.create(
                model=deepseek.MODEL,
                messages=messages,
                tools=TOOLS,
                temperature=0.6,
                stream=True,
            )
            text_acc = ""
            tool_acc: dict[int, dict] = {}
            for chunk in stream:
                if not chunk.choices:
                    continue
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    text_acc += delta.content
                    yield _sse({"type": "delta", "content": delta.content})
                if delta and delta.tool_calls:
                    for tc in delta.tool_calls:
                        acc = tool_acc.setdefault(
                            tc.index, {"id": "", "name": "", "args": ""}
                        )
                        if tc.id:
                            acc["id"] = tc.id
                        if tc.function and tc.function.name:
                            acc["name"] = tc.function.name
                        if tc.function and tc.function.arguments:
                            acc["args"] += tc.function.arguments

            if text_acc:
                full_text_parts.append(text_acc)

            if not tool_acc:
                break  # final answer reached

            assistant_msg = {
                "role": "assistant",
                "content": text_acc or None,
                "tool_calls": [
                    {
                        "id": acc["id"],
                        "type": "function",
                        "function": {"name": acc["name"], "arguments": acc["args"]},
                    }
                    for _, acc in sorted(tool_acc.items())
                ],
            }
            messages.append(assistant_msg)

            for _, acc in sorted(tool_acc.items()):
                try:
                    args = json.loads(acc["args"] or "{}")
                except json.JSONDecodeError:
                    args = {}
                result = execute_tool(conn, plan_id, acc["name"], args)
                if result.get("ok") and result.get("summary"):
                    changes.append(result["summary"])
                    yield _sse({"type": "tool", "summary": result["summary"]})
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": acc["id"],
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )

        final_text = "\n\n".join(p for p in full_text_parts if p.strip()).strip()
        if not final_text and changes:
            final_text = "Done — I've updated your plan."
        if final_text or changes:
            conn.execute(
                """INSERT INTO chat_messages (plan_id, role, content, changes_json)
                   VALUES (?, 'assistant', ?, ?)""",
                (plan_id, final_text, json.dumps(changes, ensure_ascii=False)),
            )
            conn.commit()
        yield _sse({"type": "done", "changes": changes})

        # keep the coach notes fresh — best-effort, off the hot path
        excerpt = f"User: {user_message}\nCoach: {final_text}"
        if changes:
            excerpt += f"\nPlan changes applied: {'; '.join(changes)}"
        update_profile_async(
            user_id, excerpt, f"coaching chat about the goal “{plan['goal']}”"
        )
    except Exception as exc:
        yield _sse({"type": "error", "message": str(exc)})
    finally:
        conn.close()
