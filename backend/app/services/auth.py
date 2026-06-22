"""Authentication primitives: password hashing and opaque session tokens.

Deliberately stdlib-only (no bcrypt/passlib/jwt) so the backend stays
install-friendly on Windows. Passwords use PBKDF2-HMAC-SHA256 with a per-user
salt; sessions are random tokens stored server-side so they can be revoked.
"""
import hashlib
import hmac
import secrets
import sqlite3

_ALGO = "pbkdf2_sha256"
_ITERATIONS = 200_000
_SALT_BYTES = 16
SESSION_TTL_DAYS = 30


def hash_password(password: str) -> str:
    """Return a self-describing `algo$iterations$salt$hash` string."""
    salt = secrets.token_bytes(_SALT_BYTES)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, _ITERATIONS
    )
    return f"{_ALGO}${_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    """Constant-time check of a password against a stored hash."""
    try:
        algo, iterations, salt_hex, hash_hex = stored.split("$")
        if algo != _ALGO:
            return False
        digest = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            bytes.fromhex(salt_hex),
            int(iterations),
        )
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(digest.hex(), hash_hex)


def create_session(conn: sqlite3.Connection, user_id: int) -> str:
    """Mint a new session token for a user and persist it (UTC expiry)."""
    token = secrets.token_urlsafe(32)
    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) "
        "VALUES (?, ?, datetime('now', ?))",
        (token, user_id, f"+{SESSION_TTL_DAYS} days"),
    )
    return token


def session_user(conn: sqlite3.Connection, token: str) -> sqlite3.Row | None:
    """Resolve a non-expired session token to its user row, or None."""
    return conn.execute(
        """SELECT u.* FROM sessions s
           JOIN users u ON u.id = s.user_id
           WHERE s.token = ? AND s.expires_at > datetime('now')""",
        (token,),
    ).fetchone()


def delete_session(conn: sqlite3.Connection, token: str) -> None:
    """Revoke a single session (logout)."""
    conn.execute("DELETE FROM sessions WHERE token = ?", (token,))
