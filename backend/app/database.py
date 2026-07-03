"""SQLite access layer.

Connections are created per-request (or per background job) because sqlite3
connections must not cross threads. WAL mode keeps concurrent reads cheap.
"""
import os
import sqlite3
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
# Temporary, self-contained weekly quiz HTML files — written on demand and
# deleted the moment the learner finishes the quiz (teach-style ephemeral lesson).
QUIZ_DIR = DATA_DIR / "quizzes"
DB_PATH = Path(os.environ.get("COACHERA_DB", DATA_DIR / "coachera.db"))

SCHEMA = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL DEFAULT 'Learner',
  email TEXT,
  password_hash TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Bearer-token sessions. The browser stores the opaque token and sends it as
-- `Authorization: Bearer <token>`; we validate (and can revoke) it here.
CREATE TABLE IF NOT EXISTS sessions (
  token TEXT PRIMARY KEY,
  user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS plans (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  user_id INTEGER NOT NULL DEFAULT 1 REFERENCES users(id),
  goal TEXT NOT NULL,
  template TEXT NOT NULL DEFAULT 'weekly',
  -- onboarding -> outlining -> outline -> generating -> active
  --   -> completed | failed
  status TEXT NOT NULL DEFAULT 'onboarding',
  title TEXT,
  summary TEXT,
  total_weeks INTEGER,
  error TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now')),
  updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS questions (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
  order_index INTEGER NOT NULL,
  text TEXT NOT NULL,
  options_json TEXT NOT NULL,
  answer_option TEXT,
  answer_text TEXT
);

CREATE TABLE IF NOT EXISTS weeks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
  week_number INTEGER NOT NULL,
  theme TEXT NOT NULL,
  summary TEXT
);

CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  week_id INTEGER NOT NULL REFERENCES weeks(id) ON DELETE CASCADE,
  plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
  order_index INTEGER NOT NULL,
  title TEXT NOT NULL,
  description TEXT,
  -- study | practice | project | resource
  kind TEXT NOT NULL DEFAULT 'study',
  resource_url TEXT,
  estimated_minutes INTEGER,
  completed INTEGER NOT NULL DEFAULT 0,
  completed_at TEXT
);

CREATE TABLE IF NOT EXISTS chat_messages (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
  role TEXT NOT NULL,
  content TEXT NOT NULL,
  changes_json TEXT,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Tracks the temporary weekly quizzes. One row per live quiz; the row and its
-- HTML file are both deleted the moment the learner finishes (retrieval
-- practice, teach's Phase 3). The opaque token is the capability the standalone
-- quiz page uses to be served and to retire itself, since that page (opened in a
-- new tab) carries no auth header.
CREATE TABLE IF NOT EXISTS quizzes (
  token TEXT PRIMARY KEY,
  plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
  week_id INTEGER NOT NULL REFERENCES weeks(id) ON DELETE CASCADE,
  week_number INTEGER NOT NULL,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

# Added to `users` when accounts landed; applied lazily so databases created
# before login upgrade in place.
_USER_COLUMNS = (
    "email TEXT",
    "password_hash TEXT",
)

# Added to `tasks` over time. `resources_json` is legacy (curated bundle, no
# longer written). `day_index` places a task on a weekday: 0=Monday … 6=Sunday,
# so each week splits into seven collapsible days. Legacy tasks have NULL, which
# the serializer treats as Monday.
_TASK_COLUMNS = ("resources_json TEXT", "day_index INTEGER")

# Added to `weeks` with the day-level redesign. `rest_days_json` is a JSON list
# of weekday indices (0=Mon … 6=Sun) the coach set aside as intentional rest
# days — they show green on the progress grid with nothing required.
# `scope_json` is the week's scope card {covers, excludes, aliases}: what the
# theme is exactly about, the umbrella/sibling topics its materials must NOT
# drift into, and alternate names. Written at outline time, read by resource
# grounding to keep every linked material specific to its week.
_WEEK_COLUMNS = ("rest_days_json TEXT", "scope_json TEXT")

# NOTE: the 2026-06 "stateful teaching workflow" redesign removed mission
# anchoring (the goal is simply to learn the subject) and moved the glossary +
# learner notes into per-plan workspace files (see services/workspace.py). Fresh
# databases no longer create the `learning_records` / `glossary_terms` tables or
# the `mission_*` / `communities_json` columns. Databases created before the
# redesign keep those now-orphaned tables/columns — no destructive migration is
# performed, and no code reads or writes them.


def connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db() -> None:
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    QUIZ_DIR.mkdir(parents=True, exist_ok=True)
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        # lazy migrations for the auth columns on `users` — must run before the
        # unique email index below, in case `users` predates those columns.
        for column in _USER_COLUMNS:
            try:
                conn.execute(f"ALTER TABLE users ADD COLUMN {column}")
            except sqlite3.OperationalError:
                pass  # column already there
        # One account per email; the partial clause lets the legacy default
        # user (and any future system rows) keep a NULL email without clashing.
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email "
            "ON users(email) WHERE email IS NOT NULL"
        )
        row = conn.execute("SELECT id FROM users WHERE id = 1").fetchone()
        if row is None:
            conn.execute("INSERT INTO users (id, name) VALUES (1, 'Learner')")
        # lightweight migration for databases created before attachments existed
        try:
            conn.execute("ALTER TABLE chat_messages ADD COLUMN attachment_json TEXT")
        except sqlite3.OperationalError:
            pass  # column already there
        # lazy migration for the resources + day-index columns on `tasks`
        for column in _TASK_COLUMNS:
            try:
                conn.execute(f"ALTER TABLE tasks ADD COLUMN {column}")
            except sqlite3.OperationalError:
                pass  # column already there
        # lazy migration for the rest-days column on `weeks`
        for column in _WEEK_COLUMNS:
            try:
                conn.execute(f"ALTER TABLE weeks ADD COLUMN {column}")
            except sqlite3.OperationalError:
                pass  # column already there
        conn.commit()
    finally:
        conn.close()


def get_db():
    """FastAPI dependency: one connection per request."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def touch_plan(conn: sqlite3.Connection, plan_id: int) -> None:
    conn.execute(
        "UPDATE plans SET updated_at = datetime('now') WHERE id = ?", (plan_id,)
    )
