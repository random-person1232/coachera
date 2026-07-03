"""Manual editing endpoints: the user can add/edit/delete tasks and weeks
directly from the UI, independent of the AI coach."""
import sqlite3

from fastapi import APIRouter, Depends, HTTPException

from ..database import get_db, touch_plan
from ..deps import assert_plan_owner, get_current_user
from ..schemas import TaskCreate, TaskPatch, WeekCreate, WeekPatch

router = APIRouter(prefix="/api", tags=["editing"])

VALID_KINDS = ("study", "practice", "project", "resource")


@router.patch("/tasks/{task_id}")
def patch_task(
    task_id: int,
    body: TaskPatch,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not task:
        raise HTTPException(404, "Task not found")
    assert_plan_owner(conn, task["plan_id"], user["id"])
    fields, values = [], []
    data = body.model_dump(exclude_unset=True)
    for col in (
        "title",
        "description",
        "kind",
        "resource_url",
        "estimated_minutes",
        "day_index",
    ):
        if col in data:
            if col == "kind" and data[col] not in VALID_KINDS:
                raise HTTPException(400, f"kind must be one of {VALID_KINDS}")
            fields.append(f"{col} = ?")
            values.append(data[col])
    if "completed" in data and data["completed"] is not None:
        if data["completed"]:
            fields.append("completed = 1")
            fields.append("completed_at = datetime('now')")
        else:
            fields.append("completed = 0")
            fields.append("completed_at = NULL")
    if not fields:
        raise HTTPException(400, "Nothing to update")
    values.append(task_id)
    conn.execute(f"UPDATE tasks SET {', '.join(fields)} WHERE id = ?", values)
    touch_plan(conn, task["plan_id"])
    return {"ok": True}


@router.delete("/tasks/{task_id}")
def delete_task(
    task_id: int,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    task = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
    if not task:
        raise HTTPException(404, "Task not found")
    assert_plan_owner(conn, task["plan_id"], user["id"])
    conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
    touch_plan(conn, task["plan_id"])
    return {"ok": True}


@router.post("/weeks/{week_id}/tasks")
def create_task(
    week_id: int,
    body: TaskCreate,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    week = conn.execute("SELECT * FROM weeks WHERE id = ?", (week_id,)).fetchone()
    if not week:
        raise HTTPException(404, "Week not found")
    assert_plan_owner(conn, week["plan_id"], user["id"])
    if body.kind not in VALID_KINDS:
        raise HTTPException(400, f"kind must be one of {VALID_KINDS}")
    order = conn.execute(
        "SELECT COALESCE(MAX(order_index), -1) + 1 AS n FROM tasks WHERE week_id = ?",
        (week_id,),
    ).fetchone()["n"]
    cur = conn.execute(
        """INSERT INTO tasks (week_id, plan_id, order_index, title, description,
           kind, resource_url, estimated_minutes, day_index)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            week_id,
            week["plan_id"],
            order,
            body.title,
            body.description,
            body.kind,
            body.resource_url,
            body.estimated_minutes,
            body.day_index,
        ),
    )
    touch_plan(conn, week["plan_id"])
    return {"ok": True, "id": cur.lastrowid}


@router.patch("/weeks/{week_id}")
def patch_week(
    week_id: int,
    body: WeekPatch,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    week = conn.execute("SELECT * FROM weeks WHERE id = ?", (week_id,)).fetchone()
    if not week:
        raise HTTPException(404, "Week not found")
    assert_plan_owner(conn, week["plan_id"], user["id"])
    fields, values = [], []
    data = body.model_dump(exclude_unset=True)
    for col in ("theme", "summary"):
        if col in data:
            fields.append(f"{col} = ?")
            values.append(data[col])
    if not fields:
        raise HTTPException(400, "Nothing to update")
    values.append(week_id)
    conn.execute(f"UPDATE weeks SET {', '.join(fields)} WHERE id = ?", values)
    touch_plan(conn, week["plan_id"])
    return {"ok": True}


@router.delete("/weeks/{week_id}")
def delete_week(
    week_id: int,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    week = conn.execute("SELECT * FROM weeks WHERE id = ?", (week_id,)).fetchone()
    if not week:
        raise HTTPException(404, "Week not found")
    assert_plan_owner(conn, week["plan_id"], user["id"])
    conn.execute("DELETE FROM weeks WHERE id = ?", (week_id,))
    conn.execute(
        "UPDATE weeks SET week_number = week_number - 1 WHERE plan_id = ? AND week_number > ?",
        (week["plan_id"], week["week_number"]),
    )
    conn.execute(
        "UPDATE plans SET total_weeks = (SELECT COUNT(*) FROM weeks WHERE plan_id = ?) WHERE id = ?",
        (week["plan_id"], week["plan_id"]),
    )
    touch_plan(conn, week["plan_id"])
    return {"ok": True}


@router.post("/plans/{plan_id}/weeks")
def create_week(
    plan_id: int,
    body: WeekCreate,
    conn: sqlite3.Connection = Depends(get_db),
    user: sqlite3.Row = Depends(get_current_user),
):
    assert_plan_owner(conn, plan_id, user["id"])
    conn.execute(
        "UPDATE weeks SET week_number = week_number + 1 WHERE plan_id = ? AND week_number > ?",
        (plan_id, body.after_week),
    )
    cur = conn.execute(
        "INSERT INTO weeks (plan_id, week_number, theme, summary) VALUES (?, ?, ?, ?)",
        (plan_id, body.after_week + 1, body.theme, body.summary),
    )
    conn.execute(
        "UPDATE plans SET total_weeks = (SELECT COUNT(*) FROM weeks WHERE plan_id = ?) WHERE id = ?",
        (plan_id, plan_id),
    )
    touch_plan(conn, plan_id)
    return {"ok": True, "id": cur.lastrowid}
