"""Per-plan teaching workspace — the three files that replace the old mission,
glossary table, and per-user profile (Matt Pocock's /teach skill, productized).

Each plan owns a folder ``backend/data/plans/{plan_id}/`` holding:

- ``NOTES.md``      — the coach's private notes on this learner: their level,
                      schedule, preferences, what's working. Seeded from intake
                      answers, refined after every conversation. Never shown in
                      the UI; it only grounds the prompts.
- ``RESOURCES.md``  — a running list of the real learning materials gathered for
                      this plan. Seeded from the generated plan's links, appended
                      to whenever the coach finds something. Backend-only.
- ``glossary.html`` — the plan's vocabulary. Each term carries a short
                      ``definition`` (the keyword note the LEARNER may see) and a
                      deeper ``context`` written only for the AI (hidden from the
                      learner). A ``glossary.json`` sidecar is the machine source
                      of truth; the ``.html`` file is the rendered artifact.

Everything here is best-effort: a failed read returns empty, a failed write is
swallowed, so the workspace can never block plan creation or a chat turn.
"""
import html
import json
import threading
from pathlib import Path

from ..database import DATA_DIR
from . import deepseek

_write_lock = threading.Lock()

WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


# ---------------------------------------------------------------------------
# Weekday helpers — one home for the 0–6 day semantics shared by the plan
# generator, the coach's edit tools, and the exporters. Kept next to WEEKDAYS so
# every reader/writer of a day agrees on what a valid day is.
# ---------------------------------------------------------------------------

def _safe_day(value):
    """Tolerant int parse: "3"/"3.0"/3.0 -> 3; None/"x" -> None."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return None


def clamp_day(value, default: int = 0) -> int:
    """Coerce a model-supplied weekday to a valid 0–6 index (else ``default``)."""
    v = _safe_day(value)
    return v if v is not None and 0 <= v <= 6 else default


def clean_rest_days(raw) -> list[int]:
    """Dedupe + sort a raw day list to valid 0–6 weekdays. JSON booleans are ints
    in Python, so drop them rather than treat True/False as days."""
    out: set[int] = set()
    for d in raw or []:
        if isinstance(d, bool):
            continue
        v = _safe_day(d)
        if v is not None and 0 <= v <= 6:
            out.add(v)
    return sorted(out)


def dump_rest_days(raw) -> str:
    """``clean_rest_days`` serialized for the ``rest_days_json`` column."""
    return json.dumps(clean_rest_days(raw), ensure_ascii=False)


def rest_days_of(week_row) -> list[int]:
    """Parse the persisted ``rest_days_json`` column of a week row back to days."""
    keys = week_row.keys()
    raw = week_row["rest_days_json"] if "rest_days_json" in keys else None
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []
    return clean_rest_days(items)


def plan_dir(plan_id: int) -> Path:
    return DATA_DIR / "plans" / str(plan_id)


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8").strip()
    except (FileNotFoundError, OSError):
        return ""


def _write(path: Path, text: str) -> None:
    with _write_lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


# ---------------------------------------------------------------------------
# NOTES.md — the learner profile, now scoped to a single plan/subject.
# ---------------------------------------------------------------------------

def _notes_path(plan_id: int) -> Path:
    return plan_dir(plan_id) / "NOTES.md"


def read_notes(plan_id: int) -> str:
    return _read(_notes_path(plan_id))


NOTES_SYSTEM = """You maintain "coach notes": a concise profile of ONE learner \
working through ONE study plan, read by their AI coach before every \
conversation. Rewrite the FULL notes each time, merging the existing notes with \
whatever the new excerpt reveals. Rules:
- Markdown, under 200 words, exactly these sections: \
**Level & background** / **Schedule & constraints** / **Preferences** / \
**Wins so far** / **Struggles & blockers**. Use "—" for an empty section.
- Only facts evidenced by the notes or the excerpt. No speculation, no filler.
- Keep the essence: skill level, time per week, materials they own, proof \
they've shown, recurring obstacles, the tone they respond to. Drop stale or \
superseded details.
- Write in third person ("They…"). Output ONLY the markdown notes."""


def seed_notes(plan_id: int, goal: str, qa_pairs: list[tuple[str, str]]) -> None:
    """Write the initial NOTES.md straight from the intake answers (no LLM call),
    so plan generation and the first coaching turn already know the learner."""
    lines = [f"# Coach notes — {goal}", "", "## Intake answers"]
    if qa_pairs:
        lines += [f"- {q} → {a}" for q, a in qa_pairs]
    else:
        lines.append("- —")
    _write(_notes_path(plan_id), "\n".join(lines))


def _rewrite_notes(plan_id: int, excerpt: str, context: str) -> None:
    current = read_notes(plan_id)
    resp = deepseek.client().chat.completions.create(
        model=deepseek.MODEL,
        messages=[
            {"role": "system", "content": NOTES_SYSTEM},
            {
                "role": "user",
                "content": (
                    f"CURRENT NOTES:\n{current or '(none yet)'}\n\n"
                    f"NEW EXCERPT ({context}):\n{excerpt}\n\n"
                    "Rewrite the full coach notes now."
                ),
            },
        ],
        temperature=0.3,
        max_tokens=600,
    )
    text = (resp.choices[0].message.content or "").strip()
    if text:
        _write(_notes_path(plan_id), text)


def update_notes_async(plan_id: int, excerpt: str, context: str) -> None:
    """Fire-and-forget notes rewrite; never blocks or raises."""

    def job():
        try:
            _rewrite_notes(plan_id, excerpt, context)
        except Exception:
            pass  # notes updates are best-effort

    threading.Thread(target=job, daemon=True).start()


# ---------------------------------------------------------------------------
# RESOURCES.md — the running list of real learning materials.
# ---------------------------------------------------------------------------

def _resources_path(plan_id: int) -> Path:
    return plan_dir(plan_id) / "RESOURCES.md"


def read_resources(plan_id: int) -> str:
    return _read(_resources_path(plan_id))


def seed_resources(plan_id: int, goal: str, weeks: list[dict]) -> None:
    """Build RESOURCES.md from the generated plan's linked tasks. ``weeks`` is a
    list of {week_number, theme, links:[{title, url, note}]}."""
    lines = [
        f"# Learning resources — {goal}",
        "",
        "_Real materials gathered for this plan. The coach adds to this as you go._",
    ]
    any_links = False
    for w in weeks:
        links = w.get("links") or []
        if not links:
            continue
        any_links = True
        lines += ["", f"## Week {w.get('week_number')} — {w.get('theme', '')}".rstrip(" —")]
        for link in links:
            note = f" — {link['note']}" if link.get("note") else ""
            lines.append(f"- [{link.get('title') or link['url']}]({link['url']}){note}")
    if not any_links:
        lines += ["", "_No links yet — ask your coach for materials as you go._"]
    _write(_resources_path(plan_id), "\n".join(lines))


def append_resource(plan_id: int, title: str, url: str, note: str = "") -> None:
    """Append one material the coach found to RESOURCES.md."""
    url = (url or "").strip()
    if not url.startswith(("http://", "https://")):
        return
    current = read_resources(plan_id)
    heading = "## Added along the way"
    note_md = f" — {note.strip()}" if note and note.strip() else ""
    entry = f"- [{(title or url).strip()}]({url}){note_md}"
    if not current:
        current = f"# Learning resources\n\n{heading}"
    elif heading not in current:
        current = f"{current}\n\n{heading}"
    _write(_resources_path(plan_id), f"{current}\n{entry}")


# ---------------------------------------------------------------------------
# glossary — keyword definitions (learner-visible) + AI context (hidden).
# ---------------------------------------------------------------------------

def _glossary_json_path(plan_id: int) -> Path:
    return plan_dir(plan_id) / "glossary.json"


def _glossary_html_path(plan_id: int) -> Path:
    return plan_dir(plan_id) / "glossary.html"


def read_glossary(plan_id: int) -> list[dict]:
    """Full glossary entries (term, definition, context, aliases) — for the AI."""
    raw = _read(_glossary_json_path(plan_id))
    if not raw:
        return []
    try:
        items = json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return []
    out = []
    for it in items if isinstance(items, list) else []:
        if isinstance(it, dict) and str(it.get("term", "")).strip():
            out.append(
                {
                    "term": str(it.get("term", "")).strip(),
                    "definition": str(it.get("definition", "")).strip(),
                    "context": str(it.get("context", "")).strip(),
                    "aliases": str(it.get("aliases", "")).strip(),
                }
            )
    return out


def public_glossary(plan_id: int) -> list[dict]:
    """Learner-visible part only: term + definition + aliases, no AI context.
    Alphabetised for the read-only glossary panel on the plan page."""
    items = read_glossary(plan_id)
    items.sort(key=lambda g: g["term"].lower())
    return [
        {"term": g["term"], "definition": g["definition"], "aliases": g["aliases"] or None}
        for g in items
    ]


def glossary_for_prompt(plan_id: int, limit: int = 30) -> list[dict]:
    """Compact term + definition list to feed the quiz prompt (learner-level)."""
    return [
        {"term": g["term"], "definition": g["definition"]}
        for g in read_glossary(plan_id)[:limit]
    ]


def glossary_for_coach(plan_id: int, limit: int = 40) -> list[dict]:
    """Full glossary the coach reads back — including the AI-only ``context`` and
    ``aliases`` it recorded (the deeper tier that grounds its explanations)."""
    return [
        {
            "term": g["term"],
            "definition": g["definition"],
            "context": g["context"],
            "aliases": g["aliases"],
        }
        for g in read_glossary(plan_id)[:limit]
    ]


def _render_glossary_html(plan_id: int, items: list[dict]) -> None:
    """Render glossary.html: a learner-facing keyword list plus an AI-context
    block (kept in the file as the working artifact)."""
    rows = []
    for g in sorted(items, key=lambda x: x["term"].lower()):
        term = html.escape(g["term"])
        definition = html.escape(g["definition"])
        aliases = (
            f'<span class="aliases">not: {html.escape(g["aliases"])}</span>'
            if g.get("aliases")
            else ""
        )
        context = (
            f'<p class="context" data-ai-only="true">{html.escape(g["context"])}</p>'
            if g.get("context")
            else ""
        )
        rows.append(
            f'  <dt>{term} {aliases}</dt>\n'
            f'  <dd>{definition}{context}</dd>'
        )
    body = "\n".join(rows) or "  <dt>—</dt>\n  <dd>No terms yet.</dd>"
    doc = (
        "<!DOCTYPE html>\n<meta charset='utf-8'>\n<title>Glossary</title>\n"
        "<style>body{font-family:system-ui;max-width:42rem;margin:2rem auto;"
        "color:#23271f}dt{font-weight:650;margin-top:1rem}dd{margin:.2rem 0 0;"
        "color:#444}.aliases{color:#999;font-size:.85em;font-weight:400}"
        ".context{color:#8a8a8a;font-size:.9em;font-style:italic}</style>\n"
        f"<h1>Glossary</h1>\n<dl>\n{body}\n</dl>"
    )
    _write(_glossary_html_path(plan_id), doc)


def _save_glossary(plan_id: int, items: list[dict]) -> None:
    _write(
        _glossary_json_path(plan_id),
        json.dumps(items, ensure_ascii=False, indent=2),
    )
    _render_glossary_html(plan_id, items)


def add_glossary_term(
    plan_id: int,
    term: str,
    definition: str,
    context: str = "",
    aliases: str = "",
) -> bool:
    """Upsert one term (case-insensitive on the term). Returns True if it was a
    new term, False if it refined an existing one."""
    term = (term or "").strip()
    definition = (definition or "").strip()
    if not term or not definition:
        return False
    items = read_glossary(plan_id)
    for entry in items:
        if entry["term"].lower() == term.lower():
            entry["definition"] = definition
            if context.strip():
                entry["context"] = context.strip()
            if aliases.strip():
                entry["aliases"] = aliases.strip()
            _save_glossary(plan_id, items)
            return False
    items.append(
        {
            "term": term,
            "definition": definition,
            "context": context.strip(),
            "aliases": aliases.strip(),
        }
    )
    _save_glossary(plan_id, items)
    return True


def seed_glossary(plan_id: int, terms: list[dict]) -> None:
    """Bulk-seed the glossary from the generated plan. Each item is
    {term, definition, context?}. Replaces any existing glossary."""
    clean = []
    seen = set()
    for t in terms or []:
        if not isinstance(t, dict):
            continue
        term = str(t.get("term", "")).strip()
        definition = str(t.get("definition", "")).strip()
        if not term or not definition or term.lower() in seen:
            continue
        seen.add(term.lower())
        clean.append(
            {
                "term": term,
                "definition": definition,
                "context": str(t.get("context", "")).strip(),
                "aliases": str(t.get("aliases", "")).strip(),
            }
        )
    if clean:
        _save_glossary(plan_id, clean)
