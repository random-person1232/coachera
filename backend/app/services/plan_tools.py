"""Function-calling tools the AI coach can use to edit a plan, plus their
executors. Every executor verifies ownership against plan_id so the model can
never touch another plan's rows.
"""
import json
import sqlite3

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "add_task",
            "description": (
                "Add a new task to an existing week of the plan. Always give the "
                "task a 'description': 1-2 plain-language sentences on what it "
                "involves and why it matters, so it never appears as a bare "
                "title. Add a resource_url too when a specific reading or video "
                "anchors the task."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "week_number": {"type": "integer"},
                    "title": {"type": "string"},
                    "description": {
                        "type": "string",
                        "description": (
                            "1-2 plain sentences explaining what the task means "
                            "and why it matters at this point in the plan."
                        ),
                    },
                    "kind": {
                        "type": "string",
                        "enum": ["study", "practice", "project", "resource"],
                    },
                    "estimated_minutes": {"type": "integer"},
                    "resource_url": {"type": "string"},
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
                "should change. Use the task id from the plan context."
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
                        "estimated_minutes": t["estimated_minutes"],
                        "completed": bool(t["completed"]),
                    }
                    for t in tasks
                ],
            }
        )
    return json.dumps(out, ensure_ascii=False)
