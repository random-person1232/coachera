"""DeepSeek API wrapper (OpenAI-compatible endpoint).

The API key lives in backend/.env (git-ignored). Never hardcode it.
"""
import json
import os
import re
import threading
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

MODEL = "deepseek-chat"
# The reasoning model — reserved for the ONE low-volume, high-leverage call per
# plan (outline decomposition), where taxonomy quality sets the ceiling for
# everything downstream. All high-volume calls stay on the cheap chat model.
REASONER_MODEL = "deepseek-reasoner"
_client: OpenAI | None = None
_client_lock = threading.Lock()


def client() -> OpenAI:
    # Double-checked locking: callers now include the concurrent resource-enrich
    # threadpool and Starlette's chat threadpool, so build the singleton under a
    # lock instead of an unguarded check-then-set.
    global _client
    if _client is None:
        with _client_lock:
            if _client is None:
                key = os.environ.get("DEEPSEEK_API_KEY")
                if not key:
                    raise RuntimeError(
                        "DEEPSEEK_API_KEY is not set. Copy backend/.env.example "
                        "to backend/.env and fill in your key."
                    )
                _client = OpenAI(
                    api_key=key, base_url="https://api.deepseek.com", timeout=180
                )
    return _client


def _loads_json(content: str) -> dict:
    """Parse model output as JSON, tolerating a ```json fence (the reasoner
    sometimes wraps its final answer even when asked for bare JSON)."""
    text = content.strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return json.loads(text)


def chat_json(
    messages: list[dict],
    temperature: float = 0.7,
    model: str = MODEL,
    max_tokens: int = 8000,
) -> dict:
    """Call DeepSeek in JSON mode and parse the result, retrying once on bad JSON.

    ``max_tokens`` is a real cost lever on the reasoner model — callers using
    REASONER_MODEL should cap it to what the answer actually needs."""
    last_error: Exception | None = None
    for _ in range(2):
        resp = client().chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            response_format={"type": "json_object"},
            max_tokens=max_tokens,
        )
        content = resp.choices[0].message.content or ""
        try:
            return _loads_json(content)
        except json.JSONDecodeError as exc:
            last_error = exc
    raise RuntimeError(f"DeepSeek returned invalid JSON: {last_error}")


def _str_list(value, limit: int, item_chars: int = 60) -> list[str]:
    """Sanitize a model-returned list into deduped, trimmed strings."""
    if not isinstance(value, list):
        return []
    out: list[str] = []
    for v in value:
        s = str(v).strip()[:item_chars]
        if s and s not in out:
            out.append(s)
        if len(out) >= limit:
            break
    return out


def _notes_block(notes: str) -> str:
    if not notes:
        return ""
    return (
        "\n\nCOACH NOTES on this learner (use these; do not contradict them):\n"
        f"{notes}\n"
    )


# The four questions every plan asks, verbatim. They are deterministic (not
# model-generated) so they are always present and well-formed. The fourth has
# no options: an empty options list marks a free-text question (the learner
# types something or skips it).
FIXED_QUESTIONS: list[dict] = [
    {
        "text": "How much time can you give this each week?",
        "options": ["Under 2 hours", "2–4 hours", "5–8 hours", "More than 8 hours"],
    },
    {
        "text": "Over what stretch do you want to learn this?",
        "options": ["About 4 weeks", "About 6 weeks", "About 8 weeks", "About 12 weeks"],
    },
    {
        "text": "Where are you starting from?",
        "options": [
            "Total beginner — brand new to this",
            "I know a little",
            "I'm comfortable with the basics",
            "Advanced — filling in specific gaps",
        ],
    },
    {
        "text": "Anything specific you'd like your coach to know? (optional)",
        "options": [],  # free-text / None
    },
]


def generate_questions(goal: str) -> list[dict]:
    """Return the onboarding questions: the four fixed must-haves, verbatim.

    Shape: [{text, options: [str, ...]}, ...]. An empty options list marks the
    free-text question (the last one). These are deterministic — no model call —
    so intake is instant and always well-formed. `goal` is accepted but unused,
    so existing call sites don't need to change.
    """
    return [{"text": q["text"], "options": list(q["options"])} for q in FIXED_QUESTIONS]


OUTLINE_SYSTEM = """You are Coachera, an expert curriculum designer. You sketch \
the skeleton of a study plan by decomposing a subject into the REAL subdivisions \
of its domain — the distinct types, schools, paradigms, or subfields experts \
recognise — and giving each week ONE of them. The learner will edit this \
skeleton before you flesh it out, so keep each week's theme short and \
self-explanatory. Always respond with valid JSON."""


def _taxonomy_block(research: dict | None) -> str:
    """Render the structure-targeted web research for the outline prompt.

    Kept deliberately small (truncated answer + bare source titles, no content
    snippets): the outline runs on the pricier reasoner model, so this brief is
    sized to ground the taxonomy without inflating the prompt bill."""
    if not research:
        return ""
    answer = str(research.get("answer") or "").strip()[:1200]
    titles = [
        t
        for t in (
            str(s.get("title") or "").strip()
            for s in (research.get("results") or [])[:5]
        )
        if t
    ]
    if not answer and not titles:
        return ""
    lines = [
        "\nDOMAIN RESEARCH (from a live web search just now — trust THIS over "
        "memory for how the field really divides up):"
    ]
    if answer:
        lines.append(answer)
    if titles:
        lines.append("Related page titles found: " + " | ".join(titles))
    return "\n".join(lines) + "\n"


def generate_outline(
    goal: str,
    qa_pairs: list[tuple[str, str]],
    notes: str = "",
    research: dict | None = None,
) -> dict:
    """Sketch the week-by-week outline the learner edits before full generation.

    Returns {title, summary, total_weeks, weeks:[{week_number, theme, scope}]}
    where scope is {covers, excludes, aliases} — the card resource grounding
    later uses to keep each week's materials on-topic. The number of weeks
    honours the learner's stated duration; each theme is a short phrase.

    Decomposition is taxonomy-first (map the domain's real subdivisions, then
    assign weeks) so themes are distinct slices of the subject rather than
    stages of learning one concept. Runs on the reasoner model — the one
    low-volume call worth it — and falls back to the chat model on any API
    error. Raises if the model returns no usable weeks."""
    answers_block = "\n".join(f"Q: {q}\nA: {a}" for q, a in qa_pairs)
    user_prompt = f"""Sketch a week-by-week outline for learning this subject.

SUBJECT TO LEARN: {goal}

INTAKE ANSWERS:
{answers_block}
{_notes_block(notes)}{_taxonomy_block(research)}

Work in two steps:
STEP 1 — Map the domain: from the research above first (then your own \
knowledge), identify the subject's real subdivisions — its distinct types, \
schools, paradigms, subfields, or technique families as experts and \
practitioner communities divide it.
STEP 2 — Assign weeks: at most ONE early orientation week for the shared \
foundations; EVERY other week owns exactly ONE subdivision from step 1.

Rules:
- Pick a number of weeks that matches the learner's stated total duration (e.g. \
"About 6 weeks" → 6 weeks). If unstated, choose a realistic 4–10.
- Give each week ONE clear THEME: a short phrase (about 2–5 words, max ~6) that \
names what that week covers. It should read well as a chip the learner can \
rename.
- Themes must be MUTUALLY EXCLUSIVE subdivisions of the subject — no two weeks \
may cover the same concept at different depths. FORBIDDEN: several weeks that \
are stages of engaging the SAME concept.
  Bad (one concept in stages): "What is a Kritik", "Anatomy of a K", "Common K \
frameworks", "Writing a K", "Answering K arguments".
  Good (real subdivisions): "Anatomy of a Kritik", "Capitalism K", "Security K", \
"Settler Colonialism K", "Permutations", "Affirmative Ks & Topicality".
- Order the weeks so each builds on the last; the final week pulls things \
together. Cover the WHOLE subject, not just one narrow slice.
- Do NOT add tasks or detail here — only themes and their scope cards.
- Each week also carries a SCOPE CARD, later used to keep its materials \
on-topic:
  "covers": 2–4 short phrases naming exactly what is in scope that week;
  "excludes": the broader umbrella topic plus the sibling subdivisions owned by \
OTHER weeks;
  "aliases": up to 3 alternate names or abbreviations for the week's core \
concept.

Respond with JSON in exactly this shape:
{{
  "title": "short motivating plan title",
  "summary": "1-2 sentence overview of the journey",
  "total_weeks": 6,
  "weeks": [
    {{"week_number": 1, "theme": "...", "covers": ["..."], \
"excludes": ["..."], "aliases": ["..."]}}
  ]
}}"""

    messages = [
        {"role": "system", "content": OUTLINE_SYSTEM},
        {"role": "user", "content": user_prompt},
    ]
    try:
        # max_tokens caps the reasoner's spend; the outline JSON itself is small
        data = chat_json(
            messages, temperature=0.5, model=REASONER_MODEL, max_tokens=4000
        )
    except Exception:
        # the reasoner endpoint failing (or rejecting JSON mode) must never
        # block plan creation — the chat model produces a usable outline too
        data = chat_json(messages, temperature=0.5)
    weeks = []
    for w in data.get("weeks") or []:
        if not isinstance(w, dict):
            continue
        theme = str(w.get("theme", "")).strip()
        if not theme:
            continue
        weeks.append(
            {
                "week_number": len(weeks) + 1,
                "theme": theme[:80],
                "scope": {
                    "covers": _str_list(w.get("covers"), 4),
                    "excludes": _str_list(w.get("excludes"), 6),
                    "aliases": _str_list(w.get("aliases"), 3),
                },
            }
        )
    if not weeks:
        raise RuntimeError("DeepSeek returned an outline with no weeks")
    return {
        "title": str(data.get("title", "")).strip() or goal,
        "summary": str(data.get("summary", "")).strip(),
        "total_weeks": len(weeks),
        "weeks": weeks,
    }


SCOPE_SYSTEM = """You write scope cards that keep a study plan's weekly \
materials on-topic. For each weekly theme you state exactly what it covers, \
which neighbouring topics its materials must NOT drift into, and its alternate \
names. Always respond with valid JSON."""


def scope_cards_for_themes(goal: str, themes: list[str]) -> list[dict]:
    """Scope cards for themes that don't have one (the learner renamed or added
    them in the outline editor). ONE cheap chat-model call for the whole batch.

    Returns [{covers, excludes, aliases}] aligned with ``themes``; entries the
    model skipped come back empty (downstream treats empty as "no scope card")."""
    if not themes:
        return []
    theme_lines = "\n".join(f"{i}: {t}" for i, t in enumerate(themes))
    user_prompt = f"""SUBJECT BEING LEARNED: {goal}

WEEKLY THEMES (index: theme):
{theme_lines}

For EACH theme, write its scope card:
- "covers": 2–4 short phrases naming exactly what that week is about
- "excludes": the broader umbrella topic plus the sibling topics (especially \
the OTHER themes above) its materials must not drift into
- "aliases": up to 3 alternate names or abbreviations for the core concept

Respond with JSON in exactly this shape:
{{"cards": [{{"index": 0, "covers": ["..."], "excludes": ["..."], \
"aliases": ["..."]}}]}}"""

    data = chat_json(
        [
            {"role": "system", "content": SCOPE_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.0,
    )
    cards = [{"covers": [], "excludes": [], "aliases": []} for _ in themes]
    for c in data.get("cards") or []:
        if not isinstance(c, dict):
            continue
        try:
            i = int(c["index"])
        except (KeyError, ValueError, TypeError):
            continue
        if 0 <= i < len(cards):
            cards[i] = {
                "covers": _str_list(c.get("covers"), 4),
                "excludes": _str_list(c.get("excludes"), 6),
                "aliases": _str_list(c.get("aliases"), 3),
            }
    return cards


def _research_block(research: dict | None) -> str:
    """Render a live-web research brief for the plan prompt.

    teach's "never trust your parametric knowledge": this is a real summary and
    real sources pulled from the web a moment ago, so the model designs the plan
    from current, grounded understanding of the topic rather than memory."""
    if not research:
        return ""
    answer = str(research.get("answer") or "").strip()
    sources = research.get("results") or []
    if not answer and not sources:
        return ""
    lines = [
        "\nRESEARCH BRIEF (from a live web search just now — ground the plan in "
        "THIS, not memory; if anything here corrects your assumptions, defer to it):"
    ]
    if answer:
        lines.append(answer)
    if sources:
        lines.append(
            "Real, fetched sources you may cite. When a task hinges on a specific "
            "reading or video, set its resource_url to one of these exact URLs:"
        )
        for s in sources[:8]:
            title = str(s.get("title") or "").strip()
            url = str(s.get("url") or "").strip()
            if url:
                lines.append(f"- [{s.get('media_type', 'article')}] {title} — {url}")
    return "\n".join(lines) + "\n"


PLAN_SYSTEM = """You are Coachera, an expert curriculum designer and learning \
coach. You flesh out an APPROVED week-by-week outline into a realistic daily \
study sheet a real person can actually follow. You keep the learner's themes \
exactly as given, write clearly and concisely, and teach the whole subject — \
not just the narrowest path. Always respond with valid JSON."""


def _outline_block(outline: list[dict]) -> str:
    lines = ["APPROVED OUTLINE — use these weeks and themes EXACTLY, in order:"]
    for w in outline:
        line = f"- Week {w['week_number']}: {w['theme']}"
        covers = _str_list((w.get("scope") or {}).get("covers"), 4)
        if covers:
            line += f"  (in scope: {'; '.join(covers)})"
        lines.append(line)
    return "\n".join(lines)


def generate_plan(
    goal: str,
    qa_pairs: list[tuple[str, str]],
    outline: list[dict],
    notes: str = "",
    research: dict | None = None,
) -> dict:
    """Flesh out the approved outline into a daily study sheet.

    `outline` is the learner-approved [{week_number, theme}, ...]; the model must
    keep those themes and produce, per week, tasks bucketed onto weekdays
    (0=Mon … 6=Sun) plus a few rest days. Also seeds the plan's glossary.
    Returns the raw DeepSeek dict; the caller persists it. Raises if no weeks.
    """
    answers_block = "\n".join(f"Q: {q}\nA: {a}" for q, a in qa_pairs)
    user_prompt = f"""Flesh out this approved study-plan outline into a daily \
study sheet.

SUBJECT TO LEARN: {goal}

{_outline_block(outline)}
{_research_block(research)}
INTAKE ANSWERS:
{answers_block}
{_notes_block(notes)}

Write clearly and concisely throughout — plain language, no padding or filler.

Rules:
1. Produce EXACTLY one entry per outline week, in the same order, keeping each \
week's "theme" exactly as given. Do not add, drop, reorder, or rename weeks. \
Where a week lists "in scope" phrases, keep every task of that week inside that \
scope — no drifting into the broader subject in general or another week's \
territory.
2. Split each week across the SEVEN weekdays (0=Monday … 6=Sunday). Schedule \
tasks on EXACTLY SIX of the seven days, with 1–3 tasks each, sized to the \
learner's weekly time budget.
3. Leave EXACTLY ONE weekday with NO tasks — the week's single free day. Pick a \
different weekday each week so it varies, and list that one index in \
"rest_days" (a one-element array). Place no task on it. Do not call it out in \
any task or summary — the app keeps it a surprise.
4. Each week contains exactly ONE task with kind "project": a hands-on \
mini-project applying that week's theme (place it on a heavier day). The FINAL \
week's project is a capstone that pulls the learning together toward the goal.
5. Task kinds: "study" (read/watch/learn), "practice" (drill/exercise), \
"project" (build something), "resource" (set up tools, gather materials).
6. Tasks must be specific and self-contained. Bad: "Learn the basics". Good: \
"Read the PrusaSlicer docs on supports and slice one model that needs them".
6b. Each task is a TITLE plus ONE short "description": one clear sentence (two \
at most) on what to do and why it matters — never a bare title, never a wall of \
text. For a project, the description is a one-line brief of what to build.
7. RESOURCE LINKS — link generously, but only where a link belongs. For EVERY \
study task whose job is to watch or read ONE specific thing (an intro video, a \
walkthrough, a tutorial, a guide, official docs, a course lesson), set a single \
"resource_url" so the learner gets a clickable link and never has to go hunting \
for materials — that is the whole point. A separate grounding step then checks \
every link against the live web and swaps in the real page that learners most \
recommend for this week's focus, so you do not need a perfect URL: prefer an \
exact URL from the RESEARCH BRIEF when one fits, otherwise give your best \
well-known, stable source (official docs, recognised YouTube channels, Khan \
Academy, Wikipedia) — never invent an obscure one. NEVER bundle several links \
on one task: if two readings or videos matter, make them SEPARATE study tasks \
(one link each) so each can be checked off on its own. Leave "resource_url" \
null for practice, project, and setup tasks, and for any study task that is \
about thinking, reflecting, or recalling rather than consuming one specific \
resource.
8. estimated_minutes must be realistic and sum, across each week, roughly to \
the learner's weekly time budget.
9. Match tone and difficulty to the learner's stated level.
10. Build a GLOSSARY of 6–12 key terms for the WHOLE subject. For each: a short \
learner-facing "definition" (1 sentence, plain) and a deeper "context" written \
for the coach only (1–2 sentences: nuance, common confusions, how it connects).

Respond with JSON in exactly this shape:
{{
  "title": "short motivating plan title",
  "summary": "2-3 sentence overview of the journey",
  "weeks": [
    {{
      "week_number": 1,
      "theme": "(exactly the approved theme)",
      "summary": "1-2 sentences on what this week achieves",
      "rest_days": [3],
      "days": [
        {{
          "day": 0,
          "tasks": [
            {{
              "title": "...",
              "description": "...",
              "kind": "study|practice|project|resource",
              "resource_url": null,
              "estimated_minutes": 45
            }}
          ]
        }}
      ]
    }}
  ],
  "glossary": [
    {{"term": "...", "definition": "...", "context": "..."}}
  ]
}}"""

    data = chat_json(
        [
            {"role": "system", "content": PLAN_SYSTEM},
            {"role": "user", "content": user_prompt},
        ]
    )
    weeks = data.get("weeks", [])
    if not weeks:
        raise RuntimeError("DeepSeek returned a plan with no weeks")
    return data


RESOURCE_VERIFY_SYSTEM = """You verify that learning-resource links are REAL and \
USEFUL. For each item you receive the task the link is meant to support and a \
plain-text excerpt of the page that was actually fetched from the URL. You are \
the safeguard against hallucinated or off-topic links. Always respond with valid \
JSON."""


def verify_resources(items: list[dict]) -> dict[int, dict]:
    """Judge a batch of fetched resources. Each item is
    {index, task, url, fetched(bool), excerpt}. Returns
    {index: {"valid": bool, "reason": str}} for the indices the model judged.

    A second, grounded opinion on the links the plan generator proposed: the
    excerpt is real page text pulled from the live web, so the model judges what
    the page ACTUALLY says, not what it imagined the URL contains.
    """
    if not items:
        return {}
    lines = "\n".join(
        json.dumps(
            {
                "index": it["index"],
                "task": it["task"],
                "url": it["url"],
                "page_fetched": bool(it["fetched"]),
                "excerpt": (it.get("excerpt") or "")[:1500],
            },
            ensure_ascii=False,
        )
        for it in items
    )
    user_prompt = f"""Judge each learning resource below.

RULES:
- valid=true ONLY if the page clearly EXISTS and its content is ON-TOPIC and \
genuinely useful for the task, from a reputable source.
- valid=false if the excerpt shows a 404 / "page not found" / parking / login \
wall / error page, is empty, off-topic, spammy, or low quality.
- When page_fetched is false, the site refused automated access, so judge by the \
URL alone: keep it (valid=true) ONLY if it is a well-known, reputable domain AND \
the path looks like a real, specific page; otherwise valid=false.
- Be strict. When in doubt about whether the page exists or is relevant, return \
valid=false — a missing link is better than a wrong one.

ITEMS (one JSON object per line):
{lines}

Respond with JSON in exactly this shape:
{{"results": [{{"index": 0, "valid": true, "reason": "one short phrase"}}]}}"""

    data = chat_json(
        [
            {"role": "system", "content": RESOURCE_VERIFY_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.0,
    )
    out: dict[int, dict] = {}
    for r in data.get("results") or []:
        try:
            out[int(r["index"])] = {
                "valid": bool(r.get("valid")),
                "reason": str(r.get("reason", "")).strip(),
            }
        except (KeyError, ValueError, TypeError):
            continue
    return out


RESOURCE_CHOOSE_SYSTEM = """You select the single best learning resource for a \
task from a list of REAL candidate pages, each given with a plain-text excerpt \
fetched live from its URL. You judge what the pages ACTUALLY say, never an \
imagined URL. Pick only a genuinely good, on-topic, reputable page — or none if \
none qualify. Always respond with valid JSON."""


def choose_resource(task: str, candidates: list[dict], scope_brief: str = "") -> dict:
    """Pick the best replacement link for a task from real, fetched candidates.

    candidates: [{index, url, excerpt}] where excerpt is live page text.
    ``scope_brief`` (optional) states the week's exact scope and its off-scope
    umbrella/sibling topics, so "on-topic" is judged against a real contrast
    instead of loose relatedness.
    Returns {"index": int | None, "reason": str} — None means "none good enough".
    Grounded in real content (search results + fetched text), so the choice is
    never a hallucinated URL.
    """
    if not candidates:
        return {"index": None, "reason": "no candidates"}
    lines = "\n".join(
        json.dumps(
            {
                "index": c["index"],
                "url": c["url"],
                "excerpt": (c.get("excerpt") or "")[:1200],
            },
            ensure_ascii=False,
        )
        for c in candidates
    )
    scope_block = f"\n{scope_brief}\n" if scope_brief.strip() else ""
    user_prompt = f"""TASK that needs a resource:
{task}
{scope_block}
CANDIDATE PAGES (one JSON object per line; each excerpt is real text fetched \
from that URL):
{lines}

Pick the ONE best resource for this task. Rules:
- Choose only a page that clearly EXISTS (the excerpt is real content, not an \
error / parking / login page), is ON-TOPIC for the task, and is from a \
reputable source.
- If OFF-SCOPE topics are listed above, a page mainly about one of them — or \
about the broader umbrella subject in general — is a WRONG pick even when \
related. Only a page whose PRIMARY subject matches the task counts as on-topic.
- Prefer official/primary docs, well-known educational sites, or high-quality \
tutorials over blogs and aggregators.
- If NONE of the candidates is a good, on-topic, reputable fit, return index \
null. A missing link is better than a wrong one.

Respond with JSON in exactly this shape:
{{"index": 0, "reason": "one short phrase"}}  (or {{"index": null, "reason": "..."}})"""

    data = chat_json(
        [
            {"role": "system", "content": RESOURCE_CHOOSE_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.0,
    )
    raw = data.get("index", None)
    try:
        idx = int(raw) if raw is not None else None
    except (ValueError, TypeError):
        idx = None
    return {"index": idx, "reason": str(data.get("reason", "")).strip()}


RESOURCE_ASSIGN_SYSTEM = """You are Coachera's resource librarian. For ONE week \
of a study plan you receive that week's tasks and a pool of REAL candidate web \
pages — each gathered from a live search of what learners actually recommend, \
and given with a text snippet, its medium (video/article), and its source \
domain. Assign the single best learning material to each task that wants one. \
Judge only what the snippets actually show, never an imagined page. Optimise for \
two things above all: RELIABILITY (reputable, accurate, well-regarded — the kind \
of resource experienced learners and their communities point newcomers to) and \
EFFECTIVENESS (it genuinely teaches THIS, clearly and accessibly, free where \
possible). Always respond with valid JSON."""


def assign_week_resources(
    week_brief: str, tasks: list[dict], candidates: list[dict]
) -> dict[int, int | None]:
    """Distribute a week's curated candidate pool across its linkable tasks.

    ``tasks``: ``[{index, brief, kind}]`` — the study tasks that want a link.
    ``candidates``: ``[{index, url, title, media, source, community, excerpt}]``
    where each excerpt is real page text and ``community`` flags forum/Reddit
    pages (recommendation sources, not usually the material itself).

    Returns ``{task_index: candidate_index | None}`` — None means "no candidate
    is a good, reliable fit for this task; leave it unlinked". Grounded in real
    fetched content, so the choice is never a hallucinated URL. Never raises a
    parse error past chat_json; callers treat exceptions as "assign nothing".
    """
    if not tasks or not candidates:
        return {}
    task_lines = "\n".join(
        json.dumps(
            {"index": t["index"], "task": t["brief"], "kind": t.get("kind", "study")},
            ensure_ascii=False,
        )
        for t in tasks
    )
    cand_lines = "\n".join(
        json.dumps(
            {
                "index": c["index"],
                "url": c["url"],
                "title": c.get("title", ""),
                "medium": c.get("media", "article"),
                "source": c.get("source", ""),
                "community": bool(c.get("community")),
                "excerpt": (c.get("excerpt") or "")[:700],
            },
            ensure_ascii=False,
        )
        for c in candidates
    )
    user_prompt = f"""{week_brief}

TASKS THAT WANT A LINK (one JSON per line):
{task_lines}

CANDIDATE PAGES from a live web search (one JSON per line). "community": true \
marks a forum/Reddit/Q&A page where learners recommend materials — use those to \
judge WHICH material is good, and link one directly only when the thread itself \
is the best resource for the task:
{cand_lines}

For EACH task, choose the ONE candidate that is the best learning material for \
it. Rules:
- Match the medium to the task: a task about WATCHING wants a video; a task \
about READING wants an article or docs.
- Prefer reliable, effective resources — official docs, recognised \
educators/channels, widely-recommended courses or videos — over thin blogs, \
listicles, or SEO spam. Favour what the community pages show people actually \
recommend.
- Keep each pick SPECIFIC to this week's focus and to that task. If the week \
brief lists OFF-SCOPE topics, a page mainly about one of those — or about the \
broader umbrella subject in general rather than THIS week's slice of it — is a \
WRONG pick even when clearly related.
- Use any given URL for at most one task, unless one resource is genuinely the \
single best fit for two.
- If NO candidate is a good, on-topic, reliable fit for a task, return \
"candidate": null for it. Returning null is a SUCCESS, not a failure — the \
failure is linking material that drifts off this week's scope.

Respond with JSON in exactly this shape:
{{"assignments": [{{"task": 0, "candidate": 3}}, {{"task": 1, "candidate": null}}]}}"""

    data = chat_json(
        [
            {"role": "system", "content": RESOURCE_ASSIGN_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.0,
    )
    out: dict[int, int | None] = {}
    for a in data.get("assignments") or []:
        try:
            ti = int(a["task"])
        except (KeyError, ValueError, TypeError):
            continue
        raw = a.get("candidate")
        try:
            ci = int(raw) if raw is not None else None
        except (ValueError, TypeError):
            ci = None
        out[ti] = ci
    return out


SPECIFICITY_SYSTEM = """You are a strict topical-scope judge for learning \
materials. For one week of a study plan you receive the week's exact scope \
(what it covers, and the umbrella/sibling topics that are off-scope) and a \
batch of candidate pages with excerpts fetched live from each URL. For each \
page you name its PRIMARY subject: the week's specific scope, the broader \
umbrella topic, an off-scope sibling topic, or something else. Judge only what \
the excerpts actually show. Always respond with valid JSON."""


def verify_specificity(scope_brief: str, items: list[dict]) -> dict[int, bool]:
    """Contrastive check on the librarian's picks: does each page's PRIMARY
    subject match THIS week's scope, or has it drifted to the umbrella topic or
    a sibling? One batched chat-model call per week, run only over the picked
    URLs (longer excerpts are paid here, not in the wide assignment pool).

    items: [{index, url, title, excerpt}]. Returns {index: keep} — keep=True
    only for verdict "specific". Indices the model skipped are absent (callers
    decide the default)."""
    if not items:
        return {}
    lines = "\n".join(
        json.dumps(
            {
                "index": it["index"],
                "url": it["url"],
                "title": it.get("title", ""),
                "excerpt": (it.get("excerpt") or "")[:1200],
            },
            ensure_ascii=False,
        )
        for it in items
    )
    user_prompt = f"""{scope_brief}

CANDIDATE PAGES (one JSON object per line; each excerpt is real text fetched \
from that URL):
{lines}

For EACH page, judge the PRIMARY subject of the page as a whole:
- "specific" — mainly about what THIS week covers (mentioning the umbrella \
topic in passing is fine).
- "umbrella" — mainly about the broader parent subject in general (e.g. an \
overview of the whole umbrella topic that only mentions this week's focus).
- "sibling" — mainly about one of the OFF-SCOPE topics.
- "other" — anything else (off-topic, error page, too thin to tell).
Be strict: only "specific" pages get linked. When torn between "specific" and \
"umbrella", answer "umbrella".

Respond with JSON in exactly this shape:
{{"results": [{{"index": 0, "verdict": "specific"}}]}}"""

    data = chat_json(
        [
            {"role": "system", "content": SPECIFICITY_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.0,
    )
    out: dict[int, bool] = {}
    for r in data.get("results") or []:
        if not isinstance(r, dict):
            continue
        try:
            idx = int(r["index"])
        except (KeyError, ValueError, TypeError):
            continue
        out[idx] = str(r.get("verdict", "")).strip().lower() == "specific"
    return out


QUIZ_SYSTEM = """You are Coachera, an expert learning coach writing a short \
retrieval-practice quiz. A good quiz makes the learner PULL the core ideas from \
memory — effortful recall is what builds durable retention — tests only what \
matters for the goal, and never leaks the answer through formatting. Always \
respond with valid JSON."""


def generate_quiz(
    goal: str,
    week: dict,
    prior_themes: list[str] | None = None,
    glossary: list[dict] | None = None,
) -> dict:
    """Build a short multiple-choice quiz on one week's core knowledge.

    `week` = {week_number, theme, summary, tasks:[{title, description}]}.
    `prior_themes` (earlier weeks) lets the quiz interleave ONE callback question
    for spacing. Returns
    {"title", "questions": [{question, options[4], answer_index, explanation}]}.
    """
    prior_themes = prior_themes or []
    tasks_block = "\n".join(
        f"- {str(t.get('title', '')).strip()}: {str(t.get('description', '') or '').strip()}".rstrip(
            ": "
        )
        for t in week.get("tasks", [])
    )
    prior_block = ""
    if prior_themes:
        prior_block = "\nEARLIER WEEKS (for the interleaved callback question):\n" + "\n".join(
            f"- {p}" for p in prior_themes
        )
    glossary_block = ""
    if glossary:
        glossary_block = "\nGLOSSARY (use these exact terms):\n" + "\n".join(
            f"- {g['term']}: {g['definition']}" for g in glossary[:20]
        )
    interleave_rule = (
        "Make EXACTLY ONE question a callback that revisits a core idea from an "
        "earlier week listed above — interleaving strengthens retention."
        if prior_themes
        else "This is week 1, so test only this week's material."
    )
    user_prompt = f"""Write a short retrieval-practice quiz on Week \
{week.get('week_number')} of a study plan.

GOAL: {goal}
WEEK {week.get('week_number')} — {week.get('theme', '')}
{week.get('summary', '') or ''}

WHAT THIS WEEK COVERED:
{tasks_block}
{prior_block}
{glossary_block}

Rules:
1. Write 4-6 multiple-choice questions testing the CORE knowledge of this week — \
the ideas the learner must be able to recall and use, not trivia or exact wording.
2. Each question has EXACTLY 4 options, with ONE correct answer.
3. CRITICAL: make all 4 options the same length (same word count, and as close \
to the same character count as you can) so formatting never hints at the answer. \
Make every wrong option plausible.
4. Favour questions that need recall and understanding ("why / which / what \
happens if"), never simple lookups.
5. Give each question a one-sentence "explanation" of why the correct answer is \
right — shown to the learner immediately after they answer.
6. {interleave_rule}
7. Match the learner's level; reuse the glossary's exact terms.

Respond with JSON in exactly this shape:
{{
  "title": "Week {week.get('week_number')}: short check-in title",
  "questions": [
    {{
      "question": "...",
      "options": ["...", "...", "...", "..."],
      "answer_index": 0,
      "explanation": "..."
    }}
  ]
}}"""

    data = chat_json(
        [
            {"role": "system", "content": QUIZ_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.5,
    )
    questions = []
    for q in data.get("questions") or []:
        text = str(q.get("question", "")).strip()
        options = [str(o).strip() for o in q.get("options", []) if str(o).strip()]
        try:
            answer_index = int(q.get("answer_index"))
        except (TypeError, ValueError):
            answer_index = -1
        if text and len(options) >= 2 and 0 <= answer_index < len(options):
            questions.append(
                {
                    "question": text,
                    "options": options,
                    "answer_index": answer_index,
                    "explanation": str(q.get("explanation", "")).strip(),
                }
            )
    if len(questions) < 3:
        raise RuntimeError("DeepSeek returned too few usable quiz questions")
    title = str(data.get("title", "")).strip() or f"Week {week.get('week_number')} — quick check"
    return {"title": title, "questions": questions[:6]}
