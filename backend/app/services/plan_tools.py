"""Function-calling tools the AI coach can use to edit a plan, plus their
executors. Every executor verifies ownership against plan_id so the model can
never touch another plan's rows.

Tasks live on a weekday (day_index 0=Monday … 6=Sunday); weeks carry a list of
intentional rest days. The coach's glossary writes go to the per-plan workspace
file, not a database table.
"""
import json
import sqlite3

from . import resources, tavily, workspace
from .workspace import WEEKDAYS


_DAY_PROP = {
    "type": "integer",
    "description": "Weekday for the task: 0=Monday, 1=Tuesday, … 6=Sunday.",
}

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "add_task",
            "description": (
                "Add a new task to a specific weekday of an existing week. Give "
                "the task a short 'description' (one clear sentence, two at most) "
                "so it is never a bare title. Attach a single 'resource_url' only "
                "when one specific reading or video is the obvious thing for this "
                "task. If several materials matter, add them as SEPARATE study "
                "tasks (one resource_url each) so the learner can check each off "
                "on its own. Use only real URLs from find_learning_resources; "
                "never invent one."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "week_number": {"type": "integer"},
                    "day": _DAY_PROP,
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
                "required": ["week_number", "day", "title", "kind"],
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
                "when one specific page anchors the task. Use 'move_to_day' to "
                "move it to another weekday, 'move_to_week' for another week."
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
                    "move_to_day": {
                        "type": "integer",
                        "description": "Move the task to this weekday (0=Mon … 6=Sun).",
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
            "description": (
                "Update a week's theme, summary, and/or its rest days. "
                "'rest_days' is the full list of weekday indices (0=Mon … 6=Sun) "
                "that should be rest days — it replaces the existing list."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "week_number": {"type": "integer"},
                    "theme": {"type": "string"},
                    "summary": {"type": "string"},
                    "rest_days": {
                        "type": "array",
                        "items": {"type": "integer"},
                    },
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
                "the start). Later weeks are renumbered automatically. Place each "
                "task on a weekday and leave 1-3 rest days."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "after_week": {"type": "integer"},
                    "theme": {"type": "string"},
                    "summary": {"type": "string"},
                    "rest_days": {
                        "type": "array",
                        "items": {"type": "integer"},
                        "description": "Weekday indices with no tasks (0=Mon … 6=Sun).",
                    },
                    "tasks": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "title": {"type": "string"},
                                "day": _DAY_PROP,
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
                            "required": ["title", "day", "kind"],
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
            "name": "add_glossary_term",
            "description": (
                "Add or refine a term in the plan's glossary — ONLY once the user "
                "can use it correctly (compressing a concept into a tight "
                "definition is itself evidence of understanding). The "
                "'definition' is one short, plain sentence the learner sees. Put "
                "deeper nuance (common confusions, how it connects) in 'context', "
                "which only you read. Use 'aliases' for weaker synonyms to avoid."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "term": {"type": "string"},
                    "definition": {
                        "type": "string",
                        "description": "One plain sentence the learner sees.",
                    },
                    "context": {
                        "type": "string",
                        "description": "Deeper nuance for the coach only. Optional.",
                    },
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
                "Search the live web for the learning materials people actually "
                "recommend for a topic — the best videos/courses, the best "
                "guides/docs, and the Reddit/forum consensus, pooled together. "
                "Call this BEFORE telling the user to 'watch a video' or 'read "
                "about' something — never recommend a resource without a real "
                "URL, and never invent one. Use it whenever the user wants to "
                "learn the theory behind a concept, asks for articles/videos, or "
                "you need to ground your own explanation in current sources. "
                "Returns real pages with title, URL, medium, source, a "
                "'community' flag (true = a forum/Reddit page that recommends "
                "materials), and a content snippet; recommend the best 1-3 "
                "reliable, effective ones with clickable markdown links and "
                "one-line notes. To save them onto the plan, add each as its OWN "
                "study task (one resource_url each) so the learner can check each "
                "off — never bundle a list."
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
        day = workspace.clamp_day(args.get("day"))
        resource_url = args.get("resource_url") or None
        conn.execute(
            """INSERT INTO tasks (week_id, plan_id, order_index, title,
               description, kind, resource_url, estimated_minutes, day_index)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                week["id"],
                plan_id,
                _next_order_index(conn, week["id"]),
                args["title"],
                args.get("description"),
                args.get("kind", "study"),
                resource_url,
                args.get("estimated_minutes"),
                day,
            ),
        )
        if resource_url:
            workspace.append_resource(
                plan_id, args["title"], resource_url, args.get("description") or ""
            )
        return {
            "ok": True,
            "summary": (
                f"Added task “{args['title']}” to Week {week['week_number']}, "
                f"{WEEKDAYS[day]}"
            ),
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
        if "move_to_day" in args and args["move_to_day"] is not None:
            fields.append("day_index = ?")
            values.append(workspace.clamp_day(args["move_to_day"]))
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
        if args.get("resource_url"):
            workspace.append_resource(
                plan_id,
                args.get("title") or task["title"],
                args["resource_url"],
                args.get("description") or task["description"] or "",
            )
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
        if "rest_days" in args and args["rest_days"] is not None:
            fields.append("rest_days_json = ?")
            values.append(workspace.dump_rest_days(args["rest_days"]))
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
            """INSERT INTO weeks (plan_id, week_number, theme, summary, rest_days_json)
               VALUES (?, ?, ?, ?, ?)""",
            (
                plan_id,
                after + 1,
                args["theme"],
                args.get("summary"),
                workspace.dump_rest_days(args.get("rest_days")),
            ),
        )
        week_id = cur.lastrowid
        for i, t in enumerate(args.get("tasks") or []):
            conn.execute(
                """INSERT INTO tasks (week_id, plan_id, order_index, title,
                   description, kind, resource_url, estimated_minutes, day_index)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    week_id,
                    plan_id,
                    i,
                    t.get("title", "Task"),
                    t.get("description"),
                    t.get("kind", "study"),
                    t.get("resource_url"),
                    t.get("estimated_minutes"),
                    workspace.clamp_day(t.get("day")),
                ),
            )
            if t.get("resource_url"):
                workspace.append_resource(
                    plan_id,
                    t.get("title") or "Task",
                    t["resource_url"],
                    t.get("description") or "",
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

    if name == "add_glossary_term":
        term = str(args.get("term", "")).strip()
        definition = str(args.get("definition", "")).strip()
        if not term or not definition:
            return {"ok": False, "error": "add_glossary_term needs a term and definition"}
        is_new = workspace.add_glossary_term(
            plan_id,
            term,
            definition,
            context=str(args.get("context", "")).strip(),
            aliases=str(args.get("aliases", "")).strip(),
        )
        verb = "Added" if is_new else "Refined"
        return {"ok": True, "summary": f"{verb} glossary term “{term}”"}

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
        if media not in ("any", "video", "article"):
            media = "any"
        # Same community-driven curation the plan generator uses: angled searches
        # over what learners recommend (best video/course, best guide/docs, and
        # the Reddit/forum consensus), pooled and deduped.
        found = resources.gather_recommended(query, media=media, limit=10)
        results = [
            {
                "type": r.get("media_type", "article"),
                "title": r.get("title", ""),
                "url": r.get("url", ""),
                "source": r.get("source", ""),
                "community": bool(r.get("community")),
                "snippet": (r.get("content") or "")[:600],
            }
            for r in found
            if r.get("url")
        ]
        # No "summary" key on purpose: a search isn't a plan change, so the chat
        # layer won't show a "change applied" chip for it. The model turns these
        # into recommendations (and may persist them via add_task/update_task).
        return {"ok": True, "results": results}

    return {"ok": False, "error": f"Unknown tool: {name}"}


def plan_context_json(conn: sqlite3.Connection, plan_id: int) -> str:
    """Serialize the full plan (with ids, weekdays, completion state) for the
    coach, plus the learner-facing glossary."""
    plan = conn.execute("SELECT * FROM plans WHERE id = ?", (plan_id,)).fetchone()
    weeks = conn.execute(
        "SELECT * FROM weeks WHERE plan_id = ? ORDER BY week_number", (plan_id,)
    ).fetchall()
    out = {
        "goal": plan["goal"],
        "title": plan["title"],
        "summary": plan["summary"],
        "total_weeks": plan["total_weeks"],
        "glossary": workspace.glossary_for_coach(plan_id),
        "weeks": [],
    }
    for w in weeks:
        tasks = conn.execute(
            """SELECT * FROM tasks WHERE week_id = ?
               ORDER BY COALESCE(day_index, 0), order_index""",
            (w["id"],),
        ).fetchall()
        out["weeks"].append(
            {
                "week_number": w["week_number"],
                "theme": w["theme"],
                "summary": w["summary"],
                "rest_days": workspace.rest_days_of(w),
                "tasks": [
                    {
                        "task_id": t["id"],
                        "title": t["title"],
                        "description": t["description"],
                        "kind": t["kind"],
                        "day": t["day_index"] if t["day_index"] is not None else 0,
                        "day_name": WEEKDAYS[
                            t["day_index"] if t["day_index"] is not None else 0
                        ],
                        "resource_url": t["resource_url"],
                        "estimated_minutes": t["estimated_minutes"],
                        "completed": bool(t["completed"]),
                    }
                    for t in tasks
                ],
            }
        )
    return json.dumps(out, ensure_ascii=False)
