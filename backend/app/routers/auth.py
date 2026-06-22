"""Account endpoints: register, login, logout, and "who am I".

Email + password only — no email verification yet (by design). A successful
register/login returns an opaque bearer token the SPA stores and replays on
every request.
"""
import sqlite3

from fastapi import APIRouter, Depends, Header, HTTPException

from ..database import get_db
from ..deps import bearer_token, get_current_user
from ..schemas import LoginRequest, RegisterRequest
from ..services.auth import (
    create_session,
    delete_session,
    hash_password,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["auth"])


def _public_user(user: sqlite3.Row) -> dict:
    """Only the fields the client is allowed to see — never the password hash."""
    return {"id": user["id"], "email": user["email"]}


@router.post("/register")
def register(body: RegisterRequest, conn: sqlite3.Connection = Depends(get_db)):
    email = body.email.strip().lower()
    exists = conn.execute(
        "SELECT 1 FROM users WHERE email = ?", (email,)
    ).fetchone()
    if exists:
        raise HTTPException(409, "An account with that email already exists")
    cur = conn.execute(
        "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
        (email.split("@")[0], email, hash_password(body.password)),
    )
    user_id = cur.lastrowid
    token = create_session(conn, user_id)
    conn.commit()
    return {"token": token, "user": {"id": user_id, "email": email}}


@router.post("/login")
def login(body: LoginRequest, conn: sqlite3.Connection = Depends(get_db)):
    email = body.email.strip().lower()
    user = conn.execute(
        "SELECT * FROM users WHERE email = ?", (email,)
    ).fetchone()
    # Same generic message whether the email or the password was wrong.
    if (
        user is None
        or not user["password_hash"]
        or not verify_password(body.password, user["password_hash"])
    ):
        raise HTTPException(401, "Incorrect email or password")
    token = create_session(conn, user["id"])
    conn.commit()
    return {"token": token, "user": _public_user(user)}


@router.post("/logout")
def logout(
    authorization: str | None = Header(default=None),
    conn: sqlite3.Connection = Depends(get_db),
):
    token = bearer_token(authorization)
    if token:
        delete_session(conn, token)
    return {"ok": True}


@router.get("/me")
def me(user: sqlite3.Row = Depends(get_current_user)):
    return {"user": _public_user(user)}
