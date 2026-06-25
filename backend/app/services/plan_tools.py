"""Function-calling tools the AI coach can use to edit a plan, plus their
executors. Every executor verifies ownership against plan_id so the model can
never touch another plan's rows.
"""
import json
import sqlite3

from . import tavily

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "add_task",
            "description": (
                "Add a new task to an existing week of the plan. Give the task a "
                "short 'description' (one clear sentence, two at most) so it is "
                "never a bare title. Attach a single 'resource_url' only when one "
                "specific reading or video is the obvious thing for this task. If "
                "several materials matter, add them as SEPARATE study tasks (one "
                "resource_url each) so the learner can check each off on its own — "
                "never pile a list of links onto one task. Use only real URLs "
                "from find_learning_resources; never invent one."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "week_number": {"type": "integer"},
                    "title": {"type": "string"},
                    "description": {
                        "type": "string",
                        "description": (
                            "One clear sentence (two at most) on what the task "
                            "means and why it matters here. Keep it concise."
                        ),
                    },
                    "kind": {
                        "type": "string",
                        "enum": ["study", "practice", "project", "resource"],
                    },
                    "estimated_minutes": {"type": "integer"},
                    "resource_url": {
                        "type": "string",
                        "description": (
                            "A single real link for this task — the URL to the "
                            "material. Omit it for tasks that don't need one."
                        ),
                    },
                },
                "required": ["week_number", "title", "kind"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_task",
            "description": (
                "Update fields of an existing task. Only pass the fields that "
                "should change. Use the task id from the plan context. Set a "
                "single 'resource_url' (a real link from find_learning_resources) "
                "when one specific page anchors the task; for several materials, "
                "add separate study tasks instead of bundling links here."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "task_id": {"type": "integer"},
                    "title": {"type": "string"},
                    "description": {"type": "string"},
                    "kind": {
                        "type": "string",
                        "enum": ["study", "practice", "project", "resource"],
                    },
                    "estimated_minutes": {"type": "integer"},
                    "resource_url": {"type": "string"},
                    "completed": {"type": "boolean"},
                    "move_to_week": {
                        "type": "integer",
                        "description": "Move the task to this week number.",
                    },
                },
                "required": ["task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_task",
            "description": "Delete a task from the plan.",
            "parameters": {
                "type": "object",
                "properties": {"task_id": {"type": "integer"}},
                "required": ["task_id"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "update_week",
            "description": "Update a week's theme and/or summary.",
            "parameters": {
                "type": "object",
                "properties": {
                    "week_number": {"type": "integer"},
                    "theme": {"type": "string"},
                    "summary": {"type": "string"},
                },
                "required": ["week_number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_week",
            "description": (
                "Insert a new week after the given week number (0 = insert at "
                "the start). Later weeks are renumbered automatically."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "after_week": {"type": "integer"},
                    "theme": {"type": "string"},
                    "summary": {"type": "string"},
                    "tasks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "description": {
                                    "type": "string",
                                    "description": (
                                        "1-2 plain sentences on what the task "
                                        "means and why it matters. Always set "
                                        "this so no task is a bare title."
                                    ),
                                },
                                "kind": {
                                    "type": "string",
                                    "enum": [
                                        "study",
                                        "practice",
                                        "project",
                                        "resource",
                                    ],
                                },
                                "estimated_minutes": {"type": "integer"},
                                "resource_url": {"type": "string"},
                            },
                            "required": ["title", "kind"],
                        },
                    },
                },
                "required": ["after_week", "theme"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_week",
            "description": (
                "Delete an entire week and all its tasks. Later weeks are "
                "renumbered. Use sparingly and only when the user agrees."
            ),
            "parameters": {
                "type": "object",
                "properties": {"week_number": {"type": "integer"}},
                "required": ["week_number"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "record_learning",
            "description": (
                "Capture a durable learning record when the user DEMONSTRATES "
                "understanding (with evidence), discloses prior knowledge, "
                "corrects a misconception, or shifts their mission. This is "
                "decision-grade memory that shapes what you teach next — not a "
                "journal. Do NOT record material merely covered; wait for "
                "evidence the user can actually use the concept."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "kind": {
                        "type": "string",
                        "enum": [
                            "demonstrated",
                            "prior-knowledge",
                            "misconception-corrected",
                            "mission-shift",
                        ],
                    },
                    "title": {
                        "type": "string",
                        "description": "Short title of what is now known.",
                    },
                    "insight": {
                        "type": "string",
                        "description": (
                            "1-3 sentences: what was learned (or established) "
                            "and why it changes what to teach next."
                        ),
                    },
                    "evidence": {
                        "type": "string",
                        "description": (
                            "How they demonstrated it — a question answered, a "
                            "photo shared, prior experience cited."
                        ),
                    },
                    "supersedes": {
                        "type": "integer",
                        "description": (
                            "Id of an earlier learning record this corrects or "
                            "replaces, if any."
                        ),
                    },
                },
                "required": ["kind", "title", "insight"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "add_glossary_term",
            "description": (
                "Add a term to the plan's glossary — ONLY once the user can use "
                "it correctly (compressing a concept into a tight definition is "
                "itself evidence of understanding). Keep the definition to 1-2 "
                "sentences describing what the term IS. Be opinionated: when "
                "several words mean the same thing, define the best one and put "
                "the weaker synonyms in 'aliases' as words to avoid."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "term": {"type": "string"},
                    "definition": {"type": "string"},
                    "aliases": {
                        "type": "string",
                        "description": (
                            "Comma-separated weaker synonyms to avoid. Optional."
                        ),
                    },
                },
                "required": ["term", "definition"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_learning_resources",
            "description": (
                "Search the live web for real, high-quality learning materials "
                "(videos and articles) on a topic. Call this BEFORE telling the "
                "user to 'watch a video' or 'read about' something — never "
                "recommend a resource without a real URL, and never invent one. "
                "Use it whenever the user wants to learn the theory behind a "
                "concept, asks for articles/videos, or you need to ground your "
                "own explanation in current sources. Returns real pages with "
                "title, URL, and a content snippet; recommend the best 1-3 with "
                "clickable markdown links and one-line notes. To save them onto "
                "the plan, add each as its OWN study task (one resource_url each) "
                "so the learner can check each off — never bundle a list."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": (
                            "What to learn, e.g. 'what is a Kritik in policy "
                            "debate — in-depth explanation and examples'."
                        ),
                    },
                    "media": {
                        "type": "string",
                        "enum": ["any", "video", "article"],
                        "description": "Bias the search toward a medium. Default 'any'.",
                    },
                },
                "required": ["query"],
            },
        },
    },
]

_RECORD_KINDS = (
    "demonstrated",
    "prior-knowledge",
    "misconception-corrected",
    "mission-shift",
)


def _week_by_number(conn: sqlite3.Connection, plan_id: int, week_number: int):
    return conn.execute(
        "SELECT * FROM weeks WHERE plan_id = ? AND week_number = ?",
        (plan_id, week_number),
    ).fetchone()


def _next_order_index(conn: sqlite3.Connection, week_id: int) -> int:
    row = conn.execute(
        "SELECT COALESCE(MAX(order_index), -1) + 1 AS n FROM tasks WHERE week_id = ?",
        (week_id,),
    ).fetchone()
    return row["n"]


_RESOURCE_TYPES = ("video", "article", "course", "docs")


def clean_resources(raw) -> list[dict]:
    """Validate/normalize a curated resource list into at most 5 clean entries
    of {type, title, url, source, note}. Drops anything without a real URL and
    title. Used both when persisting model output and when reading it back."""
    if not isinstance(raw, list):
        return []
    out: list[dict] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        title = str(item.get("title") or "").strip()
        if not url.startswith(("http://", "https://")) or not title:
            continue
        rtype = str(item.get("type") or "article").strip().lower()
        if rtype not in _RESOURCE_TYPES:
            rtype = "article"
        out.append(
            {
                "type": rtype,
                "title": title[:200],
                "url": url,
                "source": str(item.get("source") or "").strip()[:120],
                "note": str(item.get("note") or "").strip()[:300],
            }
        )
        if len(out) >= 5:
            break
    return out


def resources_of(task_row: sqlite3.Row) -> list[dict]:
    """Parse the curated resources stored on a task row (empty list if none)."""
    keys = task_row.keys()
    raw = task_row["resources_json"] if "resources_json" in keys else None
    if not raw:
        return []
    try:
        return clean_resources(json.loads(raw))
    except (json.JSONDecodeError, TypeError):
        return []


def execute_tool(
    conn: sqlite3.Connection, plan_id: int, name: str, args: dict
) -> dict:
    """Run one tool call, commit, and return {ok, summary} for the model/UI."""
    try:
        result = _dispatch(conn, plan_id, name, args)
        conn.commit()
        return result
    except Exception as exc:  # surface errors to the model so it can recover
        conn.rollback()
        return {"ok": False, "error": str(exc)}


def _dispatch(conn: sqlite3.Connection, plan_id: int, name: str, args: dict) -> dict:
    if name == "add_task":
        week = _week_by_number(conn, plan_id, int(args["week_number"]))
        if not week:
            return {"ok": False, "error": f"Week {args['week_number']} not found"}
        conn.execute(
            """INSERT INTO tasks (week_id, plan_id, order_index, title,
               description, kind, resource_url, estimated_minutes)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                week["id"],
                plan_id,
                _next_order_index(conn, week["id"]),
                args["title"],
                args.get("description"),
                args.get("kind", "study"),
                args.get("resource_url"),
                args.get("estimated_minutes"),
            ),
        )
        return {
            "ok": True,
            "summary": f"Added task “{args['title']}” to Week {week['week_number']}",
        }

    if name == "update_task":
        task = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND plan_id = ?",
            (int(args["task_id"]), plan_id),
        ).fetchone()
        if not task:
            return {"ok": False, "error": f"Task {args['task_id']} not found"}
        fields, values = [], []
        for col in ("title", "description", "kind", "resource_url", "estimated_minutes"):
            if col in args and args[col] is not None:
                fields.append(f"{col} = ?")
                values.append(args[col])
        if "completed" in args and args["completed"] is not None:
            if args["completed"]:
                fields.append("completed = 1")
                fields.append("completed_at = datetime('now')")
            else:
                fields.append("completed = 0")
                fields.append("completed_at = NULL")
        if "move_to_week" in args and args["move_to_week"] is not None:
            week = _week_by_number(conn, plan_id, int(args["move_to_week"]))
            if not week:
                return {"ok": False, "error": f"Week {args['move_to_week']} not found"}
            fields.append("week_id = ?")
            values.append(week["id"])
            fields.append("order_index = ?")
            values.append(_next_order_index(conn, week["id"]))
        if not fields:
            return {"ok": False, "error": "No fields to update"}
        values.extend([int(args["task_id"]), plan_id])
        conn.execute(
            f"UPDATE tasks SET {', '.join(fields)} WHERE id = ? AND plan_id = ?",
            values,
        )
        return {"ok": True, "summary": f"Updated task “{task['title']}”"}

    if name == "delete_task":
        task = conn.execute(
            "SELECT * FROM tasks WHERE id = ? AND plan_id = ?",
            (int(args["task_id"]), plan_id),
        ).fetchone()
        if not task:
            return {"ok": False, "error": f"Task {args['task_id']} not found"}
        conn.execute("DELETE FROM tasks WHERE id = ?", (task["id"],))
        return {"ok": True, "summary": f"Deleted task “{task['title']}”"}

    if name == "update_week":
        week = _week_by_number(conn, plan_id, int(args["week_number"]))
        if not week:
            return {"ok": False, "error": f"Week {args['week_number']} not found"}
        fields, values = [], []
        for col in ("theme", "summary"):
            if col in args and args[col] is not None:
                fields.append(f"{col} = ?")
                values.append(args[col])
        if not fields:
            return {"ok": False, "error": "No fields to update"}
        values.append(week["id"])
        conn.execute(f"UPDATE weeks SET {', '.join(fields)} WHERE id = ?", values)
        return {"ok": True, "summary": f"Updated Week {week['week_number']}"}

    if name == "add_week":
        after = int(args["after_week"])
        conn.execute(
            """UPDATE weeks SET week_number = week_number + 1
               WHERE plan_id = ? AND week_number > ?""",
            (plan_id, after),
        )
        cur = conn.execute(
            "INSERT INTO weeks (plan_id, week_number, theme, summary) VALUES (?, ?, ?, ?)",
            (plan_id, after + 1, args["theme"], args.get("summary")),
        )
        week_id = cur.lastrowid
        for i, t in enumerate(args.get("tasks") or []):
            conn.execute(
                """INSERT INTO tasks (week_id, plan_id, order_index, title,
                   description, kind, resource_url, estimated_minutes)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    week_id,
                    plan_id,
                    i,
                    t.get("title", "Task"),
                    t.get("description"),
                    t.get("kind", "study"),
                    t.get("resource_url"),
                    t.get("estimated_minutes"),
                ),
            )
        conn.execute(
            "UPDATE plans SET total_weeks = (SELECT COUNT(*) FROM weeks WHERE plan_id = ?) WHERE id = ?",
            (plan_id, plan_id),
        )
        return {
            "ok": True,
            "summary": f"Inserted new Week {after + 1}: “{args['theme']}”",
        }

    if name == "delete_week":
        week = _week_by_number(conn, plan_id, int(args["week_number"]))
        if not week:
            return {"ok": False, "error": f"Week {args['week_number']} not found"}
        conn.execute("DELETE FROM weeks WHERE id = ?", (week["id"],))
        conn.execute(
            """UPDATE weeks SET week_number = week_number - 1
               WHERE plan_id = ? AND week_number > ?""",
            (plan_id, week["week_number"]),
        )
        conn.execute(
            "UPDATE plans SET total_weeks = (SELECT COUNT(*) FROM weeks WHERE plan_id = ?) WHERE id = ?",
            (plan_id, plan_id),
        )
        return {"ok": True, "summary": f"Deleted Week {week['week_number']}"}

    if name == "record_learning":
        title = str(args.get("title", "")).strip()
        insight = str(args.get("insight", "")).strip()
        if not title or not insight:
            return {"ok": False, "error": "record_learning needs a title and insight"}
        kind = args.get("kind", "demonstrated")
        if kind not in _RECORD_KINDS:
            kind = "demonstrated"
        cur = conn.execute(
            """INSERT INTO learning_records (plan_id, kind, title, insight, evidence)
               VALUES (?, ?, ?, ?, ?)""",
            (plan_id, kind, title, insight, args.get("evidence")),
        )
        new_id = cur.lastrowid
        supersedes = args.get("supersedes")
        if supersedes:
            conn.execute(
                """UPDATE learning_records SET superseded_by = ?
                   WHERE id = ? AND plan_id = ?""",
                (new_id, int(supersedes), plan_id),
            )
        return {"ok": True, "summary": f"Noted a milestone: “{title}”"}

    if name == "add_glossary_term":
        term = str(args.get("term", "")).strip()
        definition = str(args.get("definition", "")).strip()
        if not term or not definition:
            return {"ok": False, "error": "add_glossary_term needs a term and definition"}
        aliases = args.get("aliases") or None
        existing = conn.execute(
            "SELECT id FROM glossary_terms WHERE plan_id = ? AND term = ? COLLATE NOCASE",
            (plan_id, term),
        ).fetchone()
        if existing:
            conn.execute(
                "UPDATE glossary_terms SET definition = ?, aliases = ? WHERE id = ?",
                (definition, aliases, existing["id"]),
            )
            return {"ok": True, "summary": f"Refined glossary term “{term}”"}
        conn.execute(
            """INSERT INTO glossary_terms (plan_id, term, definition, aliases)
               VALUES (?, ?, ?, ?)""",
            (plan_id, term, definition, aliases),
        )
        return {"ok": True, "summary": f"Added “{term}” to your glossary"}

    if name == "find_learning_resources":
        query = str(args.get("query", "")).strip()
        if not query:
            return {"ok": False, "error": "find_learning_resources needs a query"}
        if not tavily.available():
            return {
                "ok": False,
                "error": "Web search is not configured (no TAVILY_API_KEY).",
            }
        media = str(args.get("media", "any")).strip().lower()
        if media == "video":
            query = f"{query} video tutorial"
        elif media == "article":
            query = f"{query} in-depth article guide"
        found = tavily.search(query, max_results=8)
        results = [
            {
                "type": r.get("media_type", "article"),
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "source": r.get("source", ""),
                "snippet": (r.get("content") or "")[:600],
            }
            for r in found.get("results", [])
            if r.get("url")
        ]
        # No "summary" key on purpose: a search isn't a plan change, so the chat
        # layer won't show a "change applied" chip for it. The model turns these
        # into recommendations (and may persist them via add_task/update_task).
        return {"ok": True, "answer": found.get("answer", ""), "results": results}

    return {"ok": False, "error": f"Unknown tool: {name}"}


def mission_of(plan: sqlite3.Row) -> dict | None:
    """Assemble the structured mission stored on a plan row, or None if unset."""
    keys = plan.keys()
    why = plan["mission_why"] if "mission_why" in keys else None
    if not why:
        return None
    raw = plan["mission_success_json"] if "mission_success_json" in keys else None
    try:
        success = json.loads(raw) if raw else []
    except (json.JSONDecodeError, TypeError):
        success = []
    return {
        "why": why,
        "success": success if isinstance(success, list) else [],
        "constraints": (plan["mission_constraints"] if "mission_constraints" in keys else "") or "",
        "out_of_scope": (plan["mission_out_of_scope"] if "mission_out_of_scope" in keys else "") or "",
    }


def communities_of(plan: sqlite3.Row) -> list[dict]:
    """Parse the stored communities list (the 'wisdom' leg) off a plan row."""
    raw = plan["communities_json"] if "communities_json" in plan.keys() else None
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []
    out = []
    for c in items if isinstance(items, list) else []:
        if not isinstance(c, dict):
            continue
        name = str(c.get("name", "")).strip()
        if name:
            out.append(
                {
                    "name": name,
                    "url": c.get("url") or None,
                    "why": str(c.get("why", "")).strip(),
                }
            )
    return out


def learning_records(
    conn: sqlite3.Connection, plan_id: int, limit: int = 20
) -> list[dict]:
    """Most-recent-first learning records — the decision-grade memory that
    drives the coach's zone-of-proximal-development calls."""
    rows = conn.execute(
        "SELECT * FROM learning_records WHERE plan_id = ? ORDER BY id DESC LIMIT ?",
        (plan_id, limit),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "kind": r["kind"],
            "title": r["title"],
            "insight": r["insight"],
            "evidence": r["evidence"],
            "superseded_by": r["superseded_by"],
            "created_at": r["created_at"],
        }
        for r in rows
    ]


def glossary_terms(conn: sqlite3.Connection, plan_id: int) -> list[dict]:
    """The plan's canonical vocabulary, alphabetised."""
    rows = conn.execute(
        "SELECT * FROM glossary_terms WHERE plan_id = ? ORDER BY term COLLATE NOCASE",
        (plan_id,),
    ).fetchall()
    return [
        {
            "id": r["id"],
            "term": r["term"],
            "definition": r["definition"],
            "aliases": r["aliases"],
        }
        for r in rows
    ]


def plan_context_json(conn: sqlite3.Connection, plan_id: int) -> str:
    """Serialize the full plan (with ids and completion state) for the coach."""
    plan = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
    weeks = conn.execute(
        "SELECT * FROM weeks WHERE plan_id = ? ORDER BY week_number", (plan_id,)
    ).fetchall()
    out = {
        "goal": plan["goal"],
        "title": plan["title"],
        "summary": plan["summary"],
        "total_weeks": plan["total_weeks"],
        "mission": mission_of(plan),
        "communities": communities_of(plan),
        "learning_records": learning_records(conn, plan_id),
        "glossary": glossary_terms(conn, plan_id),
        "weeks": [],
    }
    for w in weeks:
        tasks = conn.execute(
            "SELECT * FROM tasks WHERE week_id = ? ORDER BY order_index", (w["id"],)
        ).fetchall()
        out["weeks"].append(
            {
                "week_number": w["week_number"],
                "theme": w["theme"],
                "summary": w["summary"],
                "tasks": [
                    {
                        "task_id": t["id"],
                        "title": t["title"],
                        "description": t["description"],
                        "kind": t["kind"],
                        "resource_url": t["resource_url"],
                        "resources": resources_of(t),
                        "estimated_minutes": t["estimated_minutes"],
                        "completed": bool(t["completed"]),
                    }
                    for t in tasks
                ],
            }
        )
    return json.dumps(out, ensure_ascii=False)
