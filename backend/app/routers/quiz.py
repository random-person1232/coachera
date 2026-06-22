"""Temporary weekly quizzes — teach's Phase 3 retrieval practice.

Flow:
  POST /api/weeks/{week_id}/quiz   (authed)  generate a quiz, write its HTML
                                             file, return an opaque token + url
  GET  /api/quiz/{token}           (token)   serve the standalone quiz page
  POST /api/quiz/{token}/complete  (token)   delete the file + row (retire it)

The view/complete routes are token-gated rather than auth-gated: the quiz page is
opened in a new browser tab and carries no Authorization header, so the
unguessable token in its URL is its only credential. Generation is fully authed.
"""
import secrets
import sqlite3

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from ..database import QUIZ_DIR, connect, get_db
from ..deps import assert_plan_owner, get_current_user
from ..schemas import QuizCompleteRequest
from ..services import deepseek
from ..services.plan_tools import glossary_terms, mission_of
from ..services.profile import update_profile_async
from ..services.quiz_html import render_quiz_html

router = APIRouter(prefix="/api", tags=["quiz"])


def _quiz_path(token: str):
    return QUIZ_DIR / f"{token}.html"


def _retire(token: str) -> None:
    """Best-effort delete of a quiz's HTML file."""
    try:
        _quiz_path(token).unlink(missing_ok=True)
    except OSError:
        pass


_RETIRED_PAGE = (
    "<!DOCTYPE html><meta charset='utf-8'>"
    "<title>Quiz retired</title>"
    "<body style='font-family:system-ui;background:#f7f2e7;color:#2e3326;"
    "text-align:center;padding:64px 20px'>"
    "<h1 style='font-family:Georgia,serif'>This quiz is no longer available</h1>"
    "<p style='color:#6f6a58'>It was completed and retired. Head back to your "
    "plan to generate a fresh one.</p></body>"
)


@router.post("/weeks/{week_id}/quiz")
def create_quiz(
    week_id: int,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    week = conn.execute("SELECT * FROM weeks WHERE id = ?", (week_id,)).fetchone()
    if not week:
        raise HTTPException(404, "Week not found")
    plan = assert_plan_owner(conn, week["plan_id"], user["id"])

    tasks = conn.execute(
        "SELECT title, description FROM tasks WHERE week_id = ? ORDER BY order_index",
        (week_id,),
    ).fetchall()
    if not tasks:
        raise HTTPException(400, "This week has no tasks to quiz on yet")

    prior_themes = [
        r["theme"]
        for r in conn.execute(
            """SELECT theme FROM weeks WHERE plan_id = ? AND week_number < ?
               ORDER BY week_number""",
            (week["plan_id"], week["week_number"]),
        ).fetchall()
    ]
    week_payload = {
        "week_number": week["week_number"],
        "theme": week["theme"],
        "summary": week["summary"],
        "tasks": [{"title": t["title"], "description": t["description"]} for t in tasks],
    }
    quiz = deepseek.generate_quiz(
        plan["goal"],
        week_payload,
        prior_themes,
        mission=mission_of(plan),
        glossary=glossary_terms(conn, week["plan_id"]),
    )

    # Retire any earlier live quiz for this week so files never pile up.
    for old in conn.execute(
        "SELECT token FROM quizzes WHERE week_id = ?", (week_id,)
    ).fetchall():
        _retire(old["token"])
    conn.execute("DELETE FROM quizzes WHERE week_id = ?", (week_id,))

    token = secrets.token_urlsafe(24)
    QUIZ_DIR.mkdir(parents=True, exist_ok=True)
    _quiz_path(token).write_text(
        render_quiz_html(quiz, week["week_number"], week["theme"], token),
        encoding="utf-8",
    )
    conn.execute(
        """INSERT INTO quizzes (token, plan_id, week_id, week_number)
           VALUES (?, ?, ?, ?)""",
        (token, week["plan_id"], week_id, week["week_number"]),
    )
    return {"token": token, "url": f"/api/quiz/{token}"}


@router.get("/quiz/{token}", response_class=HTMLResponse)
def view_quiz(token: str):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT token FROM quizzes WHERE token = ?", (token,)
        ).fetchone()
    finally:
        conn.close()
    path = _quiz_path(token)
    if not row or not path.exists():
        return HTMLResponse(_RETIRED_PAGE, status_code=404)
    return HTMLResponse(path.read_text(encoding="utf-8"))


@router.post("/quiz/{token}/complete")
def complete_quiz(token: str, body: QuizCompleteRequest):
    conn = connect()
    try:
        row = conn.execute(
            "SELECT * FROM quizzes WHERE token = ?", (token,)
        ).fetchone()
        if not row:
            return {"ok": True}  # already retired — idempotent
        plan = conn.execute(
            "SELECT user_id, goal FROM plans WHERE id = ?", (row["plan_id"],)
        ).fetchone()
        conn.execute("DELETE FROM quizzes WHERE token = ?", (token,))
        conn.commit()
    finally:
        conn.close()

    _retire(token)

    # A quiz score is evidence of retention — fold it into the coach's notes so
    # future coaching pitches at the right level. Best-effort, off the hot path.
    if plan:
        excerpt = (
            f"Took the Week {row['week_number']} retrieval quiz and scored "
            f"{body.score}/{body.total}."
        )
        update_profile_async(
            plan["user_id"], excerpt, f"weekly quiz for the goal “{plan['goal']}”"
        )
    return {"ok": True}
