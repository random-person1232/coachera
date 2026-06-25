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
  -- preparing -> onboarding -> generating -> active -> completed | failed
  status TEXT NOT NULL DEFAULT 'preparing',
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

-- ADR-style learning records: decision-grade insights the coach captures when
-- the learner demonstrates understanding, discloses prior knowledge, corrects a
-- misconception, or shifts the mission. Drives the "zone of proximal
-- development" calculation for what to teach next. (Matt Pocock's /teach skill.)
CREATE TABLE IF NOT EXISTS learning_records (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
  -- demonstrated | prior-knowledge | misconception-corrected | mission-shift
  kind TEXT NOT NULL DEFAULT 'demonstrated',
  title TEXT NOT NULL,
  insight TEXT NOT NULL,
  evidence TEXT,
  superseded_by INTEGER,
  created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

-- The plan's canonical vocabulary. A term is only added once the learner can
-- use it correctly — compressing a concept into a tight definition is itself
-- evidence of understanding.
CREATE TABLE IF NOT EXISTS glossary_terms (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  plan_id INTEGER NOT NULL REFERENCES plans(id) ON DELETE CASCADE,
  term TEXT NOT NULL,
  definition TEXT NOT NULL,
  aliases TEXT,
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

# Columns added to `plans` after the first release. Each is applied lazily in
# init_db() so existing databases upgrade in place. `mission_*` capture the
# structured "why / success / constraints / out of scope" that grounds every
# teaching decision; `communities_json` lists where the learner tests skills in
# the real world (the "wisdom" leg of knowledge/skills/wisdom).
_PLAN_COLUMNS = (
    "mission_why TEXT",
    "mission_success_json TEXT",
    "mission_constraints TEXT",
    "mission_out_of_scope TEXT",
    "communities_json TEXT",
)

# Added to `users` when accounts landed; applied lazily so databases created
# before login upgrade in place.
_USER_COLUMNS = (
    "email TEXT",
    "password_hash TEXT",
)

# Added to `tasks` when web-search curation landed. `resources_json` holds the
# curated learning materials for a task — a JSON list of
# {type, title, url, source, note} (teach's RESOURCES.md "Knowledge" entries:
# real, high-trust videos/articles, each with a one-line annotation). The
# single `resource_url` stays as the task's primary anchor; this is the fuller
# 2-5 item reading/watching list.
_TASK_COLUMNS = ("resources_json TEXT",)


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
        # lazy migrations for the mission + communities columns on `plans`
        for column in _PLAN_COLUMNS:
            try:
                conn.execute(f"ALTER TABLE plans ADD COLUMN {column}")
            except sqlite3.OperationalError:
                pass  # column already there
        # lazy migration for the curated-resources column on `tasks`
        for column in _TASK_COLUMNS:
            try:
                conn.execute(f"ALTER TABLE tasks ADD COLUMN {column}")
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
