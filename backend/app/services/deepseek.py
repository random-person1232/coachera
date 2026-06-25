"""DeepSeek API wrapper (OpenAI-compatible endpoint).

The API key lives in backend/.env (git-ignored). Never hardcode it.
"""
import json
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

MODEL = "deepseek-chat"
_client: OpenAI | None = None


def client() -> OpenAI:
    global _client
    if _client is None:
        key = os.environ.get("DEEPSEEK_API_KEY")
        if not key:
            raise RuntimeError(
                "DEEPSEEK_API_KEY is not set. Copy backend/.env.example to "
                "backend/.env and fill in your key."
            )
        _client = OpenAI(api_key=key, base_url="https://api.deepseek.com", timeout=180)
    return _client


def chat_json(messages: list[dict], temperature: float = 0.7) -> dict:
    """Call DeepSeek in JSON mode and parse the result, retrying once on bad JSON."""
    last_error: Exception | None = None
    for _ in range(2):
        resp = client().chat.completions.create(
            model=MODEL,
            messages=messages,
            temperature=temperature,
            response_format={"type": "json_object"},
            max_tokens=8000,
        )
        content = resp.choices[0].message.content or ""
        try:
            return json.loads(content)
        except json.JSONDecodeError as exc:
            last_error = exc
    raise RuntimeError(f"DeepSeek returned invalid JSON: {last_error}")


QUESTION_SYSTEM = """You are Coachera, an expert learning coach who designs \
personalized study plans. You ask sharp, concrete intake questions before \
building a plan. Always respond with valid JSON."""


def _profile_block(profile: str) -> str:
    if not profile:
        return ""
    return (
        "\n\nWHAT THE COACH ALREADY KNOWS ABOUT THIS LEARNER "
        f"(from previous plans and conversations):\n{profile}\n"
        "Use this to skip questions you already know the answer to and to "
        "sharpen the ones you ask.\n"
    )


def generate_questions(goal: str, profile: str = "") -> list[dict]:
    """Return [{text, options: [str, ...]}, ...] for the onboarding wizard."""
    user_prompt = f"""A user wants to achieve this learning goal: "{goal}"
{_profile_block(profile)}

Write 6 to 8 multiple-choice intake questions to personalize their study plan.

Requirements:
- Cover ALL of: current skill level, weekly time available, tools/resources \
they already own, learning style preference, and the concrete outcome they \
want. Add goal-specific questions where useful (equipment, prior adjacent \
skills, deadlines).
- Every question has 4 or 5 answer options.
- Options must be CONCRETE and self-explanatory. Bad: "Beginner". \
Good: "I just unboxed my 3D printer and have never printed anything".
- Do NOT include an "Other" option; the app adds one automatically.
- Phrase everything in friendly, plain English.

Respond with JSON in exactly this shape:
{{"questions": [{{"text": "...", "options": ["...", "..."]}}]}}"""

    data = chat_json(
        [
            {"role": "system", "content": QUESTION_SYSTEM},
            {"role": "user", "content": user_prompt},
        ]
    )
    questions = data.get("questions", [])
    cleaned = []
    for q in questions:
        text = str(q.get("text", "")).strip()
        options = [str(o).strip() for o in q.get("options", []) if str(o).strip()]
        if text and len(options) >= 2:
            cleaned.append({"text": text, "options": options})
    if len(cleaned) < 3:
        raise RuntimeError("DeepSeek returned too few usable questions")
    return cleaned[:8]


MISSION_SYSTEM = """You are Coachera, an expert learning coach. Before building \
a plan you distill the learner's MISSION: the real-world reason they are \
learning this. A good mission grounds every later teaching decision. Always \
respond with valid JSON."""


def synthesize_mission(
    goal: str, qa_pairs: list[tuple[str, str]], profile: str = ""
) -> dict:
    """Distill a structured mission (why / success / constraints / out-of-scope)
    from the goal and intake answers. Mirrors the MISSION.md format from Matt
    Pocock's /teach skill, so every plan and coaching turn is grounded in the
    concrete outcome the learner actually cares about."""
    answers_block = "\n".join(f"Q: {q}\nA: {a}" for q, a in qa_pairs)
    user_prompt = f"""Distill the learner's mission from what they told you.

GOAL (their own words): {goal}

INTAKE ANSWERS:
{answers_block}
{_profile_block(profile)}

Write the mission. Rules:
- "why": 1-3 sentences. The concrete real-world goal they are chasing — what \
changes in their life or work when they have this skill. Push for the \
underlying outcome; avoid abstract framings like "to understand X". \
"Run a half marathon by October" beats "get fitter".
- "success": 3-5 specific, OBSERVABLE things the learner will be able to DO \
when they have succeeded. Each must be checkable, not a feeling.
- "constraints": one short sentence on what bounds the approach (time per \
week, budget, equipment, deadlines, learning preferences). "" if truly unknown.
- "out_of_scope": one short sentence naming adjacent topics they do NOT want \
to chase right now, to keep the plan focused. "" if none are evident.
- Write in second person ("You want to…", "You'll be able to…"). Be concrete \
and warm. Infer sensibly from the answers; do not invent facts they didn't give.

Respond with JSON in exactly this shape:
{{
  "why": "...",
  "success": ["...", "...", "..."],
  "constraints": "...",
  "out_of_scope": "..."
}}"""

    data = chat_json(
        [
            {"role": "system", "content": MISSION_SYSTEM},
            {"role": "user", "content": user_prompt},
        ],
        temperature=0.4,
    )
    why = str(data.get("why", "")).strip()
    success = [str(s).strip() for s in data.get("success", []) if str(s).strip()]
    if not why or not success:
        raise RuntimeError("DeepSeek returned an unusable mission")
    return {
        "why": why,
        "success": success[:6],
        "constraints": str(data.get("constraints", "")).strip(),
        "out_of_scope": str(data.get("out_of_scope", "")).strip(),
    }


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


def _mission_block(mission: dict | None) -> str:
    """Render a mission for inclusion in the plan prompt."""
    if not mission or not mission.get("why"):
        return ""
    lines = [
        "\nMISSION — a compass, not a cage. Use it for direction and "
        "motivation, but do NOT bend every task to serve the literal goal. The "
        "learner still needs a broad, foundational grasp of the whole topic, so "
        "teach the meta-subject well and let them branch where curiosity leads.\n"
        f"Why it matters to them:\n{mission['why']}"
    ]
    if mission.get("success"):
        lines.append("WHERE THIS IS HEADED (steer the arc this way; don't force it):")
        lines.extend(f"- {s}" for s in mission["success"])
    if mission.get("constraints"):
        lines.append(f"CONSTRAINTS: {mission['constraints']}")
    if mission.get("out_of_scope"):
        lines.append(f"OUT OF SCOPE (do not drift into): {mission['out_of_scope']}")
    return "\n".join(lines) + "\n"


PLAN_SYSTEM = """You are Coachera, an expert curriculum designer and learning \
coach. You build realistic, progressive, week-by-week study plans that a real \
person can actually follow. You write clearly and concisely, and you teach the \
whole topic — not just the narrowest path to the stated goal. Always respond \
with valid JSON."""


def generate_plan(
    goal: str,
    qa_pairs: list[tuple[str, str]],
    profile: str = "",
    mission: dict | None = None,
    research: dict | None = None,
) -> dict:
    answers_block = "\n".join(f"Q: {q}\nA: {a}" for q, a in qa_pairs)
    user_prompt = f"""Build a week-by-week study plan.

GOAL: {goal}
{_mission_block(mission)}{_research_block(research)}
INTAKE ANSWERS:
{answers_block}
{_profile_block(profile)}

Write clearly and concisely throughout — plain language, no padding or filler.

Rules:
1. Choose a total number of weeks between 4 and 10 that fits the topic and the \
user's available time. Do not pad: pick what is realistic.
2. Each week has a clear THEME and builds on the previous week.
3. Each week contains 3 to 6 tasks sized to the user's weekly time budget, plus \
exactly ONE task with kind "project": a hands-on mini-project applying that \
week's material.
4. Teach the WHOLE topic, not just the shortest path to the literal goal. Cover \
its core concepts, the main types/variations, how the pieces fit together, and \
how practitioners actually use it — a good study sheet gives a broad, \
foundational understanding of the meta-topic so the learner can branch wherever \
their curiosity takes them. The goal sets the direction; it is not a narrow track.
4b. The FINAL week's project task is a capstone that pulls the learning together \
and points at the goal. Let earlier weeks move generally toward it without \
forcing every single task to serve it.
5. Task kinds: "study" (read/watch/learn), "practice" (drill/exercise), \
"project" (build something), "resource" (set up tools, gather materials).
6. Tasks must be specific. Bad: "Learn the basics". Good: "Read the official \
PrusaSlicer docs section on supports and print one model that needs supports".
6b. Each task is just a TITLE plus ONE short sub-text: a "description" of one \
clear sentence (two at most) on what to do and why it matters here — never a \
bare title, never a wall of text. For a mini-project, the description is a \
one-line brief of what to build.
7. Keep links SPARSE and high-quality. Set a single "resource_url" only on the \
few study tasks where one specific page is the obvious thing to read or watch — \
aim for roughly 1-3 links per WEEK, not one on every task. Leave most tasks \
with just their description; the learner can research further on their own. If \
several distinct readings or videos matter, split them into SEPARATE study \
tasks (one link each) so each can be checked off on its own — NEVER bundle a \
list of resources onto one task. For any URL, FIRST prefer an exact URL from \
the RESEARCH BRIEF above (those are real, fetched pages); otherwise only \
well-known, stable sources (official docs, Khan Academy, recognised YouTube \
channels, Wikipedia). If you are not confident a URL is real, set resource_url \
to null and name the resource in the description instead. Never invent URLs.
8. estimated_minutes must be realistic and sum roughly to the user's weekly \
time budget.
9. Match the tone and difficulty to the user's stated level.
10. Also suggest 2-3 "communities": real places (a subreddit, forum, Discord, \
or local class/group) where the learner can test their skills against real \
people and pick up wisdom that lessons can't teach. Prefer high-reputation, \
well-moderated communities. For each, give a one-line "why" naming when to \
reach for it. Apply the same URL discipline as rule 7: set url to null if you \
are not confident it is real and exact. Never invent URLs.

Respond with JSON in exactly this shape:
{{
  "title": "short motivating plan title",
  "summary": "2-3 sentence overview of the journey",
  "total_weeks": 6,
  "weeks": [
    {{
      "week_number": 1,
      "theme": "...",
      "summary": "1-2 sentences on what this week achieves",
      "tasks": [
        {{
          "title": "...",
          "description": "...",
          "kind": "study|practice|project|resource",
          "resource_url": null,
          "estimated_minutes": 60
        }}
      ]
    }}
  ],
  "communities": [
    {{
      "name": "r/example",
      "url": null,
      "why": "When to reach for it."
    }}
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
    for r in data.get("results", []):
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


def choose_resource(task: str, candidates: list[dict]) -> dict:
    """Pick the best replacement link for a task from real, fetched candidates.

    candidates: [{index, url, excerpt}] where excerpt is live page text.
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
    user_prompt = f"""TASK that needs a resource:
{task}

CANDIDATE PAGES (one JSON object per line; each excerpt is real text fetched \
from that URL):
{lines}

Pick the ONE best resource for this task. Rules:
- Choose only a page that clearly EXISTS (the excerpt is real content, not an \
error / parking / login page), is ON-TOPIC for the task, and is from a \
reputable source.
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


QUIZ_SYSTEM = """You are Coachera, an expert learning coach writing a short \
retrieval-practice quiz. A good quiz makes the learner PULL the core ideas from \
memory — effortful recall is what builds durable retention — tests only what \
matters for their mission, and never leaks the answer through formatting. Always \
respond with valid JSON."""


def generate_quiz(
    goal: str,
    week: dict,
    prior_themes: list[str] | None = None,
    mission: dict | None = None,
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
{_mission_block(mission)}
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
7. Match the learner's level and mission; reuse the glossary's exact terms.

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
    for q in data.get("questions", []):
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
