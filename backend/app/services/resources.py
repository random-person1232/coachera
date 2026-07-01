"""Web-search–grounded learning resources, sourced from what learners recommend.

The job of this module is to take the burden of *finding good materials* off the
learner. When the plan generator marks a study task as "watch/read one specific
thing", we go to the live web, look at what past learners actually recommend for
that week's focus — the YouTube series and courses people swear by, the guides
and docs that get cited, the Reddit/forum threads where newcomers ask "how do I
learn this" — and attach the single best, most reliable, most effective page to
the task. The learner clicks and lands straight on the material; they never have
to go searching themselves.

Two entry points, one search engine (Tavily):

1. ``research_topic`` — before a plan is written, one grounding search gives the
   model a real, current understanding of the topic (teach: "never trust your
   parametric knowledge"). The answer + sources feed plan generation.

2. ``enrich_plan_resources`` — after the plan exists, each week is curated on its
   own. Retrieval is TASK-FIRST: every linkable task runs its own narrow,
   specific search and the results are pooled for the week, so a single broad
   week query can't dilute the specific materials (the diagnostic measured a
   narrow per-task query at 7/8 dedicated vs 4/16 for one broad week query).
   DeepSeek then assigns the best real page to each task (matching medium,
   preferring reliable + effective sources); a specificity guard rejects a pick
   that names none of the week's niche terms, and tasks still uncovered fall back
   to a fresh targeted search. A plan-wide dedupe keeps the same link off two
   tasks, and each task carries at most ONE link (no bundled lists) so it can be
   checked off on its own.

``gather_recommended`` — the shared "find what people recommend" search — is also
used by the live coach tool, so plan generation and chat curate materials the
same way.

Everything is best-effort: any failure leaves the plan untouched, so resource
grounding can never block or break plan creation. When no Tavily key is set,
callers fall back to the keyless link-checker in ``resource_check``.
"""
import re
import threading
from concurrent.futures import ThreadPoolExecutor

from . import deepseek, tavily

# --- search shape ----------------------------------------------------------
_CANDIDATES_PER_SEARCH = 8  # pages pulled per individual search
_POOL_LIMIT = 16  # candidates handed to the model per week (chat tool)
_WEEK_POOL_LIMIT = 24  # task-first week pool cap (denser than the chat-tool pool)
_TASK_WORKERS = 4  # per-task searches run concurrently within a week
_WEEK_WORKERS = 6  # weeks curated concurrently
_FALLBACK_PER_WEEK = 2  # budgets the targeted per-task searches (scaled by weeks)
_MIN_FALLBACK_BUDGET = 12  # floor so short plans still get fallbacks
_ASSIGN_EXCERPT = 700  # chars of page text per candidate handed to the model

# Forum / Q&A hosts: pages here are usually *recommendations* (people saying what
# to use), not the material itself — we search them on purpose (so the community
# consensus the learner asked for actually enters the pool) and tag them so the
# model treats them as a signal rather than the thing to link.
_COMMUNITY_HOSTS = (
    "reddit.com",
    "news.ycombinator.com",
    "stackexchange.com",
    "stackoverflow.com",
    "superuser.com",
    "quora.com",
)


class _Budget:
    """A shared, thread-safe count of remaining searches. Week workers run
    concurrently and draw from one budget so a long plan can't run up an
    unbounded Tavily bill."""

    def __init__(self, n: int) -> None:
        self._n = n
        self._lock = threading.Lock()

    def take(self) -> bool:
        with self._lock:
            if self._n <= 0:
                return False
            self._n -= 1
            return True


class _UsedUrls:
    """Thread-safe set of links already claimed by some task, so the same
    popular resource never gets pasted onto two tasks (or two weeks)."""

    def __init__(self) -> None:
        self._seen: set[str] = set()
        self._lock = threading.Lock()

    def claim(self, url: str) -> bool:
        """Claim ``url`` for a task. Returns True if it was free (now taken),
        False if another task already owns it."""
        with self._lock:
            if url in self._seen:
                return False
            self._seen.add(url)
            return True


def research_topic(goal: str) -> dict:
    """One grounding search on the goal. Returns ``{answer, results}`` (empty if
    Tavily is unavailable). The answer deepens the model's understanding; the
    results are real URLs the plan can cite."""
    if not tavily.available():
        return {"answer": "", "results": []}
    query = (
        f"{goal} — overview, key concepts, and the learning resources "
        "experienced learners most recommend"
    )
    return tavily.search(query, max_results=_CANDIDATES_PER_SEARCH, include_answer=True)


# ---------------------------------------------------------------------------
# Plan-shape helpers
# ---------------------------------------------------------------------------

def iter_tasks(data: dict):
    """Yield every task dict in a generated plan, whether tasks are nested under
    weekday ``days`` (the current shape) or directly under a week (legacy)."""
    for w in data.get("weeks", []):
        if isinstance(w, dict):
            for t in _week_task_dicts(w):
                yield t


def _week_task_dicts(week: dict) -> list[dict]:
    """Every task dict of one week, tolerating both the day-nested shape and a
    flat week-level ``tasks`` list."""
    out: list[dict] = []
    days = week.get("days")
    if days:
        for d in days if isinstance(days, list) else []:
            if isinstance(d, dict):
                out += [t for t in (d.get("tasks") or []) if isinstance(t, dict)]
    else:
        out += [t for t in (week.get("tasks") or []) if isinstance(t, dict)]
    return out


def _week_theme(week: dict) -> str:
    return str(week.get("theme") or "").strip()


def _wants_resource(task: dict) -> bool:
    # Only fill the links the generator deliberately flagged. We never add a link
    # to a task it left bare — practice/project/reflective tasks stay unlinked.
    return bool(str(task.get("resource_url") or "").strip())


def _task_brief(task: dict) -> str:
    title = str(task.get("title") or "").strip()
    desc = str(task.get("description") or "").strip()
    return f"{title} — {desc}" if desc else title


def _task_query(task: dict, topic: str) -> str:
    anchor = str(task.get("title") or task.get("description") or "").strip()
    base = f"{anchor} {topic}".strip() if topic else anchor
    return f"{base} — best recommended tutorial, video, or in-depth guide"[:380]


# ---------------------------------------------------------------------------
# Concept cleanup & niche-specificity signal
# ---------------------------------------------------------------------------
# Generic "learning" words carry no niche signal: a resource titled "intro to X"
# is no more specific than one titled "X". We strip them when deciding what makes
# a week distinctive, so the signal that survives is the actual subject matter.
_GENERIC_WORDS = {
    "introduction", "intro", "basics", "basic", "fundamentals", "fundamental",
    "guide", "tutorial", "tutorials", "course", "courses", "learn", "learning",
    "overview", "explained", "explainer", "explain", "beginner", "beginners",
    "advanced", "complete", "full", "part", "episode", "lesson", "lessons",
    "understanding", "understand", "concept", "concepts", "theory", "practice",
    "study", "studying", "review", "essentials", "masterclass", "crash",
    "series", "video", "videos", "read", "reading", "watch", "deep", "dive",
}

# Common function words that survive the length filter but carry no niche signal;
# without this a theme like "VACUUM and autovacuum" would treat "and" as
# distinctive and make the specificity guard match almost any title.
_STOPWORDS = {
    "and", "the", "for", "with", "from", "into", "onto", "your", "you", "that",
    "this", "these", "those", "how", "why", "what", "which", "when", "where",
    "who", "whom", "are", "was", "were", "been", "being", "has", "have", "had",
    "its", "out", "off", "per", "via", "but", "not", "all", "any", "can", "will",
    "would", "should", "could", "about", "over", "under", "than", "then", "them",
    "they", "their", "our", "his", "her", "hers", "using", "use", "used", "one",
    "two", "top", "get", "got", "make", "made", "vs", "versus", "etc",
}


def _concept_tokens(text: str) -> list[str]:
    """Lowercased word tokens of length >= 3 (drops punctuation and tiny words
    like 'in'/'a'/'ld' that carry no retrieval signal)."""
    return [
        t
        for t in (re.sub(r"[^\w]", "", w).lower() for w in (text or "").split())
        if len(t) >= 3
    ]


def _redundant(word: str, others: list[str]) -> bool:
    """True if ``word`` duplicates a token in ``others`` exactly or by stem
    prefix (so 'kritik' is treated as already present when 'kritiks' is)."""
    for o in others:
        if word == o:
            return True
        if len(word) >= 4 and len(o) >= 4 and (o.startswith(word) or word.startswith(o)):
            return True
    return False


def _clean_concept(theme: str, topic: str) -> str:
    """Merge a week ``theme`` with the plan ``topic`` into ONE concept phrase
    without redundant repetition. The old ``f"{theme} {topic}"`` produced e.g.
    "Capitalism Kritik Kritiks in LD debate" — broad and self-diluting; this
    yields "Capitalism Kritiks in LD debate" (the niche word kept once)."""
    theme = (theme or "").strip()
    topic = (topic or "").strip()
    if not topic:
        return theme
    if not theme:
        return topic
    tl, pl = theme.lower(), topic.lower()
    if tl in pl:  # theme already contained in topic — keep the richer topic
        return topic
    if pl in tl:
        return theme
    topic_tokens = _concept_tokens(topic)
    kept = [
        w
        for w in theme.split()
        if not _redundant(re.sub(r"[^\w]", "", w).lower(), topic_tokens)
    ]
    extra = " ".join(kept).strip()
    return f"{extra} {topic}".strip() if extra else topic


def _distinctive_tokens(theme: str, topic: str) -> list[str]:
    """The tokens that make THIS week niche-specific: theme words that are not
    already in the (broader) plan topic and are not generic learning words. For
    theme "Capitalism Kritik" + topic "Kritiks in LD debate" this yields
    ['capitalism'] — exactly the signal that separates a real Cap-K resource from
    a generic "Kritiks 101" (the parent token 'kritik' is dropped as it lives in
    the topic). Empty when the theme adds nothing distinctive (guard then off)."""
    topic_tokens = _concept_tokens(topic)
    out: list[str] = []
    for w in _concept_tokens(theme):
        if w in _GENERIC_WORDS or w in _STOPWORDS or _redundant(w, topic_tokens):
            continue
        out.append(w)
    return out


def _is_specific(candidate: dict | None, distinctive: list[str]) -> bool:
    """True if the candidate's title/url/source names at least one of the week's
    distinctive niche tokens. With no distinctive tokens we can't tell, so we do
    not block (return True). This is a cheap code-only guard — precision was not
    the bottleneck, so we deliberately avoid an LLM rerank here."""
    if not distinctive or not candidate:
        return True
    hay = " ".join(
        str(candidate.get(k, "")) for k in ("title", "url", "source")
    ).lower()
    return any(t in hay for t in distinctive)


# ---------------------------------------------------------------------------
# "What do people recommend?" — the shared community-driven search
# ---------------------------------------------------------------------------

def _is_community(host: str) -> bool:
    host = (host or "").lower()
    return any(host == h or host.endswith("." + h) for h in _COMMUNITY_HOSTS)


def _angled_queries(query: str, media: str) -> list[tuple[str, list[str] | None]]:
    """A few search angles that, together, surface what learners recommend for
    ``query``: the best video/course, the best written guide/docs, and the
    community consensus. The community angle is scoped to real forum/Reddit
    domains (``include_domains``) so that consensus actually enters the pool
    instead of being left to search-ranking chance. Each angle is
    ``(query, include_domains|None)``. Biased toward one medium when asked.

    The specific anchor LEADS each query with only minimal modifiers — burying it
    in boilerplate ("best ... tutorial to learn ... for beginners") dilutes the
    rare, high-signal tokens of a niche topic and pulls in generic matches."""
    q = query.strip()
    video = (f"{q} video tutorial or lecture", None)
    article = (f"{q} guide, tutorial, or documentation", None)
    community = (f"{q} — best recommended resources", list(_COMMUNITY_HOSTS))
    if media == "video":
        return [video, (f"{q} video course or series", None)]
    if media == "article":
        return [article, (f"{q} in-depth written guide or docs", None)]
    return [video, article, community]


def gather_recommended(
    query: str, *, media: str = "any", limit: int = _POOL_LIMIT
) -> list[dict]:
    """Run the angled recommendation searches for ``query`` and return a deduped
    pool of REAL candidate pages, each
    ``{title, url, content, source, media_type, community}``. Never raises;
    returns ``[]`` when Tavily is unavailable or nothing turns up. Shared by plan
    enrichment and the live coach tool so both curate materials the same way."""
    if not tavily.available() or not query.strip():
        return []
    pool: list[dict] = []
    seen: set[str] = set()
    for q, domains in _angled_queries(query, media):
        # answer is never read here (only research_topic uses it), so skip its
        # server-side generation to cut latency on the plan-generation hot path
        result = tavily.search(
            q,
            max_results=_CANDIDATES_PER_SEARCH,
            include_answer=False,
            include_domains=domains,
        )
        for r in result.get("results", []):
            url = str(r.get("url") or "").strip()
            if not url or url in seen or not r.get("content"):
                continue
            seen.add(url)
            pool.append({**r, "community": _is_community(r.get("source", ""))})
    return pool[:limit]


# ---------------------------------------------------------------------------
# Per-week curation
# ---------------------------------------------------------------------------

def _assign_from_pool(
    theme: str, topic: str, tasks: list[dict], pool: list[dict]
) -> dict[int, str]:
    """Ask DeepSeek to match each linkable task to its best candidate. Returns
    ``{task_index: url}`` for the tasks that got a confident, on-topic pick."""
    if not pool:
        return {}
    candidates = [
        {
            "index": i,
            "url": c["url"],
            "title": c.get("title", ""),
            "media": c.get("media_type", "article"),
            "source": c.get("source", ""),
            "community": bool(c.get("community")),
            "excerpt": (c.get("content") or "")[:_ASSIGN_EXCERPT],
        }
        for i, c in enumerate(pool)
    ]
    task_items = [
        {"index": i, "brief": _task_brief(t), "kind": str(t.get("kind") or "study")}
        for i, t in enumerate(tasks)
    ]
    week_brief = f"WEEK FOCUS: {theme}" + (f"  (subject: {topic})" if topic else "")
    try:
        mapping = deepseek.assign_week_resources(week_brief, task_items, candidates)
    except Exception:
        return {}
    out: dict[int, str] = {}
    for ti, ci in mapping.items():
        if ci is not None and 0 <= ci < len(pool) and 0 <= ti < len(tasks):
            out[ti] = pool[ci]["url"]
    return out


def _targeted_fallback(task: dict, topic: str, budget: _Budget) -> str | None:
    """One sharp per-task search for a task the week pool didn't cover: pick the
    single best real, on-topic URL from fetched page text, or None. Bounded by
    the shared fallback budget. Never raises."""
    if not budget.take():
        return None
    try:
        result = tavily.search(
            _task_query(task, topic),
            max_results=_CANDIDATES_PER_SEARCH,
            include_answer=False,
        )
    except Exception:
        return None
    usable = [
        r for r in result.get("results", []) if r.get("content") and r.get("url")
    ]
    if not usable:
        return None
    candidates = [
        {"index": i, "url": r["url"], "excerpt": r["content"]}
        for i, r in enumerate(usable)
    ]
    try:
        pick = deepseek.choose_resource(_task_brief(task), candidates)
    except Exception:
        return None
    idx = pick.get("index")
    if idx is None or not (0 <= idx < len(candidates)):
        return None
    return candidates[idx]["url"]


def _gather_for_week_tasks(tasks: list[dict], concept: str) -> list[dict]:
    """Task-first retrieval: each linkable task runs its OWN narrow search (the
    high-recall path the diagnostic measured at 7/8 dedicated, vs 4/16 for a
    single broad week query), and the results are merged into one week pool. A
    narrow per-task query keeps the specific materials from being diluted by a
    broad week query. Results are merged round-robin (rank-preserving, RRF-lite)
    so every task's top hits make the pool even under the cap. Never raises.

    These primary searches always run (one per linkable task, bounded by task
    count); only the later fallbacks draw from the shared budget."""
    if not tasks:
        return []

    def search_one(task: dict) -> list[dict]:
        try:
            res = tavily.search(
                _task_query(task, concept),
                max_results=_CANDIDATES_PER_SEARCH,
                include_answer=False,
            )
        except Exception:
            return []
        return [
            r for r in res.get("results", []) if r.get("url") and r.get("content")
        ]

    with ThreadPoolExecutor(max_workers=_TASK_WORKERS) as ex:
        per_task = list(ex.map(search_one, tasks))

    # round-robin: rank-0 of every task, then rank-1, … so no task is crowded out
    pool: list[dict] = []
    seen: set[str] = set()
    for rank in range(_CANDIDATES_PER_SEARCH):
        for results in per_task:
            if rank >= len(results):
                continue
            r = results[rank]
            url = r["url"]
            if url in seen:
                continue
            seen.add(url)
            pool.append({**r, "community": _is_community(r.get("source", ""))})
            if len(pool) >= _WEEK_POOL_LIMIT:
                return pool
    return pool


def _enrich_week(
    week: dict, tasks: list[dict], topic: str, budget: _Budget, used: _UsedUrls
) -> int:
    """Curate one week's linkable tasks in place. Returns the number that ended
    up with a real link. Every linkable task is finalised to a verified URL or
    None, so the generator's placeholder guesses never leak through. ``used``
    keeps any one link from being claimed by two tasks across the whole plan."""
    theme = _week_theme(week)
    concept = _clean_concept(theme, topic)
    # task-first: build the pool from each task's own narrow search, then let the
    # proven week-level assign distribute it (precision was not the bottleneck).
    pool = _gather_for_week_tasks(tasks, concept)
    assigned = _assign_from_pool(theme, topic, tasks, pool)

    distinctive = _distinctive_tokens(theme, topic)
    by_url = {c["url"]: c for c in pool}

    filled = 0
    for i, task in enumerate(tasks):
        # the model's pick, unless another task already claimed that exact URL
        url = assigned.get(i)
        # specificity guard: a pick that names none of the week's niche tokens
        # (e.g. a generic "Kritiks 101" for a Capitalism-Kritik task) isn't a
        # real cover — drop it so a sharp per-task search runs instead.
        if url and not _is_specific(by_url.get(url), distinctive):
            url = None
        if url and not used.claim(url):
            url = None
        # nothing from the pool fit (or it was taken / too generic) — try a sharp
        # per-task search, also deduped against everything claimed so far
        if not url:
            cand = _targeted_fallback(task, concept, budget)
            url = cand if (cand and used.claim(cand)) else None
        # a verified link replaces the generator's guess; None drops it (the task
        # keeps its description, so the learner still knows what to do)
        task["resource_url"] = url or None
        task.pop("resources", None)  # never carry a bundled list
        if url:
            filled += 1
    return filled


def enrich_plan_resources(data: dict, topic: str = "") -> dict:
    """Ground every linkable task in a freshly generated plan against what
    learners recommend on the live web, week by week. For each week, every
    linkable task runs its own narrow search; the pooled results are assigned —
    the single best real page to each task the generator flagged — replacing its
    guess, or dropping the link if nothing reliable fits. Every task is searched
    (the fallback budget scales with plan length, so a long plan's later weeks
    are never starved); one task, at most one link; no duplicate links across the
    plan. Mutates ``data`` in place; returns ``{"enriched", "weeks"}`` for
    logging.

    No-op (returns zero) when Tavily is unavailable, so the caller can fall back
    to the keyless link-checker. Never raises."""
    stats = {"enriched": 0, "weeks": 0}
    if not tavily.available():
        return stats

    weeks = []
    for w in data.get("weeks", []):
        if not isinstance(w, dict):
            continue
        linkable = [t for t in _week_task_dicts(w) if _wants_resource(t)]
        if linkable:
            weeks.append((w, linkable))
    if not weeks:
        return stats

    # primary per-task searches always run (one per linkable task, bounded by
    # task count); only the targeted fallbacks draw from this shared budget,
    # which scales with the plan so a long plan's later weeks aren't starved.
    # [step 4: revisit total search cost once the recall gain is verified]
    budget = _Budget(max(_MIN_FALLBACK_BUDGET, _FALLBACK_PER_WEEK * len(weeks)))
    used = _UsedUrls()

    def work(item) -> int:
        week, tasks = item
        try:
            return _enrich_week(week, tasks, topic, budget, used)
        except Exception:
            # never let one bad week break the rest; leave its tasks' links as the
            # generator left them (the surrounding job swallows residual risk)
            return 0

    with ThreadPoolExecutor(max_workers=_WEEK_WORKERS) as pool:
        results = list(pool.map(work, weeks))

    stats["enriched"] = sum(results)
    stats["weeks"] = len(weeks)
    return stats
