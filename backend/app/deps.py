"""Shared FastAPI dependencies for authentication and authorization.

`get_current_user` turns the `Authorization: Bearer <token>` header into a user
row (401 if missing/invalid). `assert_plan_owner` is the single authorization
gate every plan-scoped route uses so a user can only ever touch their own data.
"""
import sqlite3

from fastapi import Header, HTTPException

from .database import connect
from .services.auth import session_user


def bearer_token(authorization: str | None) -> str | None:
    """Extract the token from an `Authorization: Bearer <token>` header."""
    if not authorization:
        return None
    parts = authorization.split(None, 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip() or None
    return None


def get_current_user(
    authorization: str | None = Header(default=None),
) -> sqlite3.Row:
    """Resolve the signed-in user, or raise 401.

    Uses its own short-lived connection so it never holds one open for the
    duration of a streaming (SSE) response.
    """
    token = bearer_token(authorization)
    if not token:
        raise HTTPException(401, "Not authenticated")
    conn = connect()
    try:
        user = session_user(conn, token)
    finally:
        conn.close()
    if user is None:
        raise HTTPException(401, "Invalid or expired session")
    return user


def assert_plan_owner(
    conn: sqlite3.Connection, plan_id: int, user_id: int
) -> sqlite3.Row:
    """Return the plan only if it belongs to `user_id`; else 404.

    404 (not 403) so we never reveal that someone else's plan id exists.
    """
    plan = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
    if plan is None or plan["user_id"] != user_id:
        raise HTTPException(404, "Plan not found")
    return plan
