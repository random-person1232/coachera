"""Web-search–grounded learning resources, sourced from what learners recommend.

The job of this module is to take the burden of *finding good materials* off the
learner. When the plan generator marks a study task as "watch/read one specific
thing", we go to the live web, look at what past learners actually recommend for
that week's focus — the YouTube series and courses people swear by, the guides
and docs that get cited, the Reddit/forum threads where newcomers ask "how do I
learn this" — and attach the single best, most reliable, most effective page to
the task. The learner clicks and lands straight on the material; they never have
to go searching themselves.

Three entry points, one search engine (Tavily):

1. ``research_taxonomy`` — before the OUTLINE is written, one structure-targeted
   search grounds week decomposition in how the domain is really subdivided, so
   themes are distinct slices of the subject instead of stages of one concept.

2. ``research_topic`` — before a plan is written, one grounding search gives the
   model a real, current understanding of the topic (teach: "never trust your
   parametric knowledge"). The answer + sources feed plan generation.

3. ``enrich_plan_resources`` — after the plan exists, each week is curated on its
   own. Retrieval is TASK-FIRST: every linkable task runs its own narrow,
   specific search and the results are pooled for the week, so a single broad
   week query can't dilute the specific materials (the diagnostic measured a
   narrow per-task query at 7/8 dedicated vs 4/16 for one broad week query).

   检索→精排→分配的完整流水线（2026-07 精度修复）：
   a. 多视角检索：每个任务 2 路 scope 注入查询（任务锚点 + covers[0] 主
      视角，aliases[0] 别名视角），watch 任务另跑 1 路 YouTube 元数据检索
      （频道/播放量/时长参与排序），每周共享 1 路社区共识查询（Reddit/
      论坛域名限定）。
   b. RRF 融合 + 权威先验：所有查询结果按 Reciprocal Rank Fusion 融合——
      被多路查询命中的页面得分叠加（共识信号）——再乘可信域名白名单/
      弱源黑名单的启发式权重，SEO 农场在 LLM 之前就沉底。
   c. cross-encoder 精排（Jina Reranker v2）：整池对照 scope card 打分，
      低于阈值的伞级/兄弟漂移直接过滤，其余按相关度降序进入分配。

   DeepSeek then assigns the best real page to each task (matching medium,
   preferring reliable + effective sources), judging against the week's SCOPE
   CARD ({covers, excludes, aliases}, written at outline time) so "specific to
   this week" is a decidable contrast, not a vibe. A batched contrastive judge
   then re-checks every pick (primary subject: this week's scope vs the umbrella
   topic vs a sibling — only "specific" survives), a cheap lexical guard rejects
   picks naming none of the week's niche terms, and tasks still uncovered fall
   back to a fresh targeted search that carries the same scope contrast (and the
   same rerank filter). A plan-wide dedupe keeps the same link off two tasks,
   and each task carries at most ONE link (no bundled lists) so it can be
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

from . import deepseek, jina, tavily, workspace, youtube

# --- search shape ----------------------------------------------------------
_CANDIDATES_PER_SEARCH = 8  # pages pulled per individual search
_POOL_LIMIT = 16  # candidates handed to the model per week (chat tool)
_WEEK_POOL_LIMIT = 24  # task-first week pool cap (denser than the chat-tool pool)
_GATHER_POOL_LIMIT = 40  # 检索阶段先多收（精排前），精排后压回 _WEEK_POOL_LIMIT
_TASK_WORKERS = 4  # per-task searches run concurrently within a week
_WEEK_WORKERS = 6  # weeks curated concurrently
_FALLBACK_PER_WEEK = 2  # budgets the targeted per-task searches (scaled by weeks)
_MIN_FALLBACK_BUDGET = 12  # floor so short plans still get fallbacks
_ASSIGN_EXCERPT = 700  # chars of page text per candidate handed to the model
_YT_PER_TASK = 5  # watch 任务每个从 YouTube 元数据检索并入池的候选数

# --- 融合与精排 --------------------------------------------------------------
# RRF 平滑常数：每路查询最多 8 条、名次差异必须保留梯度，取小 K（经典 60 是
# 为长列表设计的）；同一 URL 被多路任务查询命中时得分自然叠加 = 共识信号。
_RRF_K = 10
# cross-encoder 精排阈值：实测同主题材料 ~0.5+，兄弟/伞级漂移 <0.05，
# 0.10 砍掉漂移的同时给中等相关（社区推荐帖等）留出余量。
_RERANK_THRESHOLD = 0.10
_RERANK_DOC_CHARS = 400  # 每个候选送去精排的摘要字符数（标题另计）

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

# 权威先验：在 LLM 分配之前，用启发式先给来源调权。可信 = 官方文档、
# 教育机构、公认的学习平台；弱源 = 抄作业/课件转载/SEO 农场——它们常在
# 搜索排名里靠前，但几乎从不是"学习者真正推荐的那一份材料"。
_TRUSTED_HOSTS = (
    "developer.mozilla.org",
    "khanacademy.org",
    "wikipedia.org",
    "youtube.com",
    "youtu.be",
    "freecodecamp.org",
    "coursera.org",
    "edx.org",
    "ocw.mit.edu",
    "mit.edu",
    "openstax.org",
    "britannica.com",
    "readthedocs.io",
    "github.com",
    "arxiv.org",
    "w3.org",
)
# host 以这些前缀开头视作官方文档站（docs.python.org、developer.android.com …）
_TRUSTED_PREFIXES = ("docs.", "developer.", "developers.", "learn.", "wiki.")
_TRUSTED_TLDS = (".edu", ".gov", ".ac.uk")
_WEAK_HOSTS = (
    "pinterest.com",
    "slideshare.net",
    "scribd.com",
    "coursehero.com",
    "chegg.com",
    "studocu.com",
    "brainly.com",
    "numerade.com",
    "quizlet.com",
    "answers.com",
    "blogspot.com",
    "fandom.com",
)
_TRUSTED_WEIGHT = 1.3
_WEAK_WEIGHT = 0.5


def _host_matches(host: str, hosts: tuple[str, ...]) -> bool:
    host = (host or "").lower()
    return any(host == h or host.endswith("." + h) for h in hosts)


def _authority(host: str) -> float:
    """来源的权威先验权重：可信来源加权、弱源降权、其余中性（1.0）。
    乘在 RRF 融合分上，让弱源在进入 LLM 之前就沉底。"""
    host = (host or "").lower()
    if _host_matches(host, _WEAK_HOSTS):
        return _WEAK_WEIGHT
    if (
        _host_matches(host, _TRUSTED_HOSTS)
        or host.startswith(_TRUSTED_PREFIXES)
        or host.endswith(_TRUSTED_TLDS)
    ):
        return _TRUSTED_WEIGHT
    return 1.0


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


def research_taxonomy(goal: str) -> dict:
    """One STRUCTURE-targeted search on the goal, run before the outline is
    written: how do experts and communities actually divide this subject up?
    Grounds week decomposition in the domain's real subdivisions (types,
    paradigms, subfields) instead of the model's generic learning-arc prior.
    Returns ``{answer, results}``; empty if Tavily is unavailable."""
    if not tavily.available():
        return {"answer": "", "results": []}
    query = (
        f"{goal} — the main types, branches, paradigms, and subtopics of this "
        "subject, and how experts and communities divide it up"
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


def iter_week_tasks(week: dict):
    """Yield ``(day_index, task)`` for one generated week, tolerating both the
    day-nested shape (the contract) and a flat week-level ``tasks`` list (a model
    fallback) so tasks are never silently dropped."""
    days = week.get("days")
    if days:
        for d in days if isinstance(days, list) else []:
            if not isinstance(d, dict):
                continue
            day = workspace.clamp_day(d.get("day"))
            for t in d.get("tasks") or []:
                if isinstance(t, dict):
                    yield day, t
    else:
        for t in week.get("tasks") or []:
            if isinstance(t, dict):
                yield 0, t


def _week_task_dicts(week: dict) -> list[dict]:
    """Every task dict of one week, tolerating both the day-nested shape and a
    flat week-level ``tasks`` list."""
    return [t for _day, t in iter_week_tasks(week)]


def _week_theme(week: dict) -> str:
    return str(week.get("theme") or "").strip()


def _week_scope(week: dict) -> dict:
    """The week's scope card {covers, excludes, aliases}, written at outline
    time and attached by the caller. Empty dict when the plan predates scope
    cards (or the learner's edited theme never got one) — every consumer
    degrades gracefully to the old theme-only behaviour."""
    scope = week.get("scope")
    return scope if isinstance(scope, dict) else {}


def _scope_items(scope: dict, key: str, limit: int) -> list[str]:
    return [
        s for s in (str(v).strip() for v in scope.get(key) or []) if s
    ][:limit]


def _scope_brief(theme: str, topic: str, scope: dict) -> str:
    """The week brief handed to the assignment and specificity judges. With a
    scope card it states the exact contrast (in-scope vs umbrella/siblings) that
    makes "specific" decidable; without one it degrades to the plain focus line."""
    lines = [f"WEEK FOCUS: {theme}" + (f"  (subject: {topic})" if topic else "")]
    covers = _scope_items(scope, "covers", 4)
    aliases = _scope_items(scope, "aliases", 3)
    excludes = _scope_items(scope, "excludes", 6)
    if covers:
        lines.append("IN SCOPE this week: " + "; ".join(covers))
    if aliases:
        lines.append("Also known as: " + "; ".join(aliases))
    if excludes:
        lines.append(
            "OFF-SCOPE (material mainly about these is a WRONG pick): "
            + "; ".join(excludes)
        )
    return "\n".join(lines)


def _wants_resource(task: dict) -> bool:
    # Only fill the links the generator deliberately flagged. We never add a link
    # to a task it left bare — practice/project/reflective tasks stay unlinked.
    return bool(str(task.get("resource_url") or "").strip())


def _task_brief(task: dict) -> str:
    title = str(task.get("title") or "").strip()
    desc = str(task.get("description") or "").strip()
    return f"{title} — {desc}" if desc else title


def _task_anchor(task: dict) -> str:
    return str(task.get("title") or task.get("description") or "").strip()


# 任务媒介判定：watch 类任务走视频检索（含 YouTube 元数据检索），read 类走
# 文档/文章措辞。watch 词先判——"Watch a video on…" 两类词都含，视频优先。
_VIDEO_TASK_RE = re.compile(
    r"\b(watch|video|videos|lecture|lectures|screencast|webinar|talk)\b", re.I
)
_ARTICLE_TASK_RE = re.compile(
    r"\b(read|docs?|documentation|article|articles|guide|chapter|book|paper|manual)\b",
    re.I,
)


def _task_media(task: dict) -> str:
    """'video' / 'article' / 'any' —— 由任务文字判断它想要的媒介。"""
    text = f"{task.get('title') or ''} {task.get('description') or ''}"
    if _VIDEO_TASK_RE.search(text):
        return "video"
    if _ARTICLE_TASK_RE.search(text):
        return "article"
    return "any"


def _scope_focus(scope: dict, concept: str) -> str:
    """本周检索的焦点词：优先 scope card 的 covers[0]（outline 时写下的
    "本周确切覆盖什么"），没有 scope card 时退回合并概念（老行为）。"""
    covers = _scope_items(scope, "covers", 1)
    return covers[0] if covers else concept


def _augment(anchor: str, extra: str) -> str:
    """把 scope 词并入查询锚点，但逐词去重（锚点已含的词不再堆叠）。
    查询必须保持锐利：冗余堆词会稀释 niche 高信号 token、拉回泛化结果。"""
    anchor_tokens = _concept_tokens(anchor)
    kept = [
        w
        for w in (extra or "").split()
        if not _redundant(re.sub(r"[^\w]", "", w).lower(), anchor_tokens)
    ]
    tail = " ".join(kept).strip()
    return f"{anchor} {tail}".strip() if tail else anchor


_MEDIA_HINTS = {
    "video": "video tutorial or lecture",
    "article": "guide, tutorial, or documentation",
    "any": "best tutorial, video, or in-depth guide",
}


def _task_queries(task: dict, concept: str, scope: dict) -> list[str]:
    """一个任务的 2 路检索查询，每路都注入 scope card 的锚定词：

    1. 主查询：任务锚点 + covers[0]，措辞按任务媒介匹配（watch→视频、
       read→文档）——修最大的召回泄漏：旧查询只有任务标题+泛主题，
       检索引擎看不到"本周这个子题"，泛化材料大量混入。
    2. 别名视角：同一概念的另一叫法（aliases[0]）跑一路——检索引擎按
       字面召回，好材料若用别名命名（如 "Cap K" vs "Capitalism Kritik"），
       只有别名查询才能捞到。没有别名时换 covers[1] 或换措辞，保证两路
       查询不同质。

    （每周还有一路共享的社区共识查询，在 _gather_for_week_tasks 里加。）"""
    anchor = _task_anchor(task)
    scope = scope or {}
    covers = _scope_items(scope, "covers", 2)
    aliases = _scope_items(scope, "aliases", 1)
    focus = covers[0] if covers else concept
    hint = _MEDIA_HINTS[_task_media(task)]

    primary = f"{_augment(anchor, focus)} — {hint}"[:380]
    alias = aliases[0] if aliases else ""
    if alias and alias.lower() not in primary.lower():
        second = f"{_augment(anchor, alias)} — {hint}"[:380]
    elif len(covers) > 1:
        second = f"{_augment(anchor, covers[1])} — {hint}"[:380]
    else:
        second = f"{_augment(anchor, focus)} — best recommended learning resource"[:380]
    return [primary] if second == primary else [primary, second]


def _task_query(task: dict, concept: str, scope: dict | None = None) -> str:
    """单条最锐利的任务查询（targeted fallback 用主视角那一路）。"""
    return _task_queries(task, concept, scope or {})[0]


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


def _distinctive_tokens(theme: str, topic: str, scope: dict | None = None) -> list[str]:
    """The tokens that make THIS week niche-specific: theme words that are not
    already in the (broader) plan topic and are not generic learning words. For
    theme "Capitalism Kritik" + topic "Kritiks in LD debate" this yields
    ['capitalism'] — exactly the signal that separates a real Cap-K resource from
    a generic "Kritiks 101" (the parent token 'kritik' is dropped as it lives in
    the topic). Scope-card aliases ("Cap K", "anti-capitalism critique") widen
    the net, so a great resource that names the concept by another name isn't
    rejected by the lexical guard. Empty when nothing distinctive (guard off)."""
    topic_tokens = _concept_tokens(topic)
    source = theme
    if scope:
        source = " ".join([theme, *_scope_items(scope, "aliases", 3)])
    out: list[str] = []
    for w in _concept_tokens(source):
        if w in _GENERIC_WORDS or w in _STOPWORDS or _redundant(w, topic_tokens):
            continue
        if w not in out:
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
    return _host_matches(host, _COMMUNITY_HOSTS)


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
    theme: str, topic: str, tasks: list[dict], pool: list[dict], scope: dict
) -> dict[int, str]:
    """Ask DeepSeek to match each linkable task to its best candidate. The week
    brief carries the scope card's in-scope/off-scope contrast so the model can
    actually decide "specific to this week" instead of settling for "related".
    Returns ``{task_index: url}`` for the tasks that got a confident pick."""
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
    week_brief = _scope_brief(theme, topic, scope)
    try:
        mapping = deepseek.assign_week_resources(week_brief, task_items, candidates)
    except Exception:
        return {}
    out: dict[int, str] = {}
    for ti, ci in mapping.items():
        if ci is not None and 0 <= ci < len(pool) and 0 <= ti < len(tasks):
            out[ti] = pool[ci]["url"]
    return out


def _verify_assigned(
    assigned: dict[int, str],
    by_url: dict[str, dict],
    theme: str,
    topic: str,
    scope: dict,
) -> dict[int, str]:
    """Contrastive second opinion on the assignments: keep only picks whose
    PRIMARY subject is this week's scope, not the umbrella topic or a sibling
    (the drift the lexical guard can't see — e.g. an "every Kritik explained"
    page whose title happens to name capitalism). One batched call per week,
    over the picked URLs only, with fuller excerpts than the assignment pool.

    Skipped outright when the scope card offers no off-scope contrast to judge
    against, and on any model failure — this guard must never block enrichment;
    a dropped pick just falls through to the targeted per-task search."""
    if not assigned or not _scope_items(scope, "excludes", 6):
        return assigned
    urls = sorted(set(assigned.values()))
    items = [
        {
            "index": i,
            "url": url,
            "title": (by_url.get(url) or {}).get("title", ""),
            "excerpt": ((by_url.get(url) or {}).get("content") or ""),
        }
        for i, url in enumerate(urls)
    ]
    try:
        verdicts = deepseek.verify_specificity(
            _scope_brief(theme, topic, scope), items
        )
    except Exception:
        return assigned
    # a URL the judge skipped stays (the lexical guard and fallback still apply)
    rejected = {it["url"] for it in items if verdicts.get(it["index"], True) is False}
    return {ti: u for ti, u in assigned.items() if u not in rejected}


def _targeted_fallback(
    task: dict,
    topic: str,
    budget: _Budget,
    scope: dict | None = None,
    scope_brief: str = "",
) -> str | None:
    """One sharp per-task search for a task the week pool didn't cover: pick the
    single best real, on-topic URL from fetched page text, or None. The week's
    scope brief rides along so the chooser rejects umbrella/sibling drift the
    same way the main assignment path does. Bounded by the shared fallback
    budget. Never raises.

    v2：查询同样注入 scope 焦点词；watch 任务并入 YouTube 元数据候选；
    候选先过任务级 cross-encoder 精排（低相关直接滤掉）再交给 LLM 挑。"""
    if not budget.take():
        return None
    scope = scope or {}
    try:
        result = tavily.search(
            _task_query(task, topic, scope),
            max_results=_CANDIDATES_PER_SEARCH,
            include_answer=False,
        )
    except Exception:
        return None
    usable = [
        r for r in result.get("results", []) if r.get("content") and r.get("url")
    ]
    if youtube.available() and _task_media(task) == "video":
        # 视频任务：官方元数据检索的候选排在前（自带频道/播放量质量信号）
        yt_q = _augment(_task_anchor(task), _scope_focus(scope, topic))
        usable = youtube.search_videos(yt_q, limit=_YT_PER_TASK) + usable
    if not usable:
        return None
    usable = _rerank_filter(
        f"{_task_brief(task)} — {_scope_focus(scope, topic)}",
        usable,
        _CANDIDATES_PER_SEARCH,
    )
    candidates = [
        {"index": i, "url": r["url"], "excerpt": r["content"]}
        for i, r in enumerate(usable)
    ]
    try:
        pick = deepseek.choose_resource(
            _task_brief(task), candidates, scope_brief=scope_brief
        )
    except Exception:
        return None
    idx = pick.get("index")
    if idx is None or not (0 <= idx < len(candidates)):
        return None
    return candidates[idx]["url"]


def _gather_for_week_tasks(
    tasks: list[dict], concept: str, scope: dict | None = None
) -> list[dict]:
    """任务优先检索 v2：多视角查询 + RRF 融合 + 权威先验。永不抛异常。

    每个任务跑 2 路 scope 注入查询（主视角 + 别名视角，见 _task_queries），
    watch 任务额外跑 1 路 YouTube 元数据检索；整周再共享 1 路社区共识查询
    （Reddit/论坛域名限定，"大家实际推荐什么"进池）。

    所有查询的结果按 RRF（Reciprocal Rank Fusion）融合：
    score(url) = Σ_各查询 1/(K + rank)。同一 URL 被多路查询命中，得分自然
    叠加——那正是"多个任务/多个视角都指向它"的共识信号。融合分再乘
    权威先验（官方文档/教育机构加权、SEO 弱源降权），让不可靠来源在
    LLM 分配之前就沉底。

    每个任务命中候选里的最高分保底进池，避免共识多数派把冷门任务的
    专属材料挤出池外（保留旧 round-robin 的公平性保证）。"""
    if not tasks:
        return []
    scope = scope or {}

    # (task_idx | None, kind, query, include_domains) —— None = 周级共享查询
    jobs: list[tuple[int | None, str, str, list[str] | None]] = []
    for ti, task in enumerate(tasks):
        for q in _task_queries(task, concept, scope):
            jobs.append((ti, "tavily", q, None))
        if youtube.available() and _task_media(task) == "video":
            yt_q = _augment(_task_anchor(task), _scope_focus(scope, concept))
            jobs.append((ti, "youtube", yt_q, None))
    community_q = f"{_augment(concept, _scope_focus(scope, ''))} — best recommended resources"
    jobs.append((None, "tavily", community_q[:380], list(_COMMUNITY_HOSTS)))

    def run(job: tuple) -> tuple[int | None, list[dict]]:
        ti, kind, q, domains = job
        try:
            if kind == "youtube":
                return ti, youtube.search_videos(q, limit=_YT_PER_TASK)
            res = tavily.search(
                q,
                max_results=_CANDIDATES_PER_SEARCH,
                include_answer=False,
                include_domains=domains,
            )
            return ti, [
                r for r in res.get("results", []) if r.get("url") and r.get("content")
            ]
        except Exception:
            return ti, []

    with ThreadPoolExecutor(max_workers=_TASK_WORKERS) as ex:
        ranked_lists = list(ex.map(run, jobs))

    info: dict[str, dict] = {}
    scores: dict[str, float] = {}
    hit_tasks: dict[str, set[int]] = {}
    for ti, results in ranked_lists:
        for rank, r in enumerate(results):
            url = r["url"]
            if url not in info:
                info[url] = {**r, "community": _is_community(r.get("source", ""))}
            scores[url] = scores.get(url, 0.0) + 1.0 / (_RRF_K + rank)
            if ti is not None:
                hit_tasks.setdefault(url, set()).add(ti)

    for url in scores:
        scores[url] *= _authority(info[url].get("source", ""))

    ordered = sorted(scores, key=lambda u: scores[u], reverse=True)
    # 每任务保底：先收各任务命中候选中的最高分，再按全局分补满
    pool_urls: list[str] = []
    for ti in range(len(tasks)):
        best = max(
            (u for u in ordered if ti in hit_tasks.get(u, ())),
            key=lambda u: scores[u],
            default=None,
        )
        if best and best not in pool_urls:
            pool_urls.append(best)
    for u in ordered:
        if len(pool_urls) >= _GATHER_POOL_LIMIT:
            break
        if u not in pool_urls:
            pool_urls.append(u)
    return [info[u] for u in pool_urls[:_GATHER_POOL_LIMIT]]


# ---------------------------------------------------------------------------
# cross-encoder 精排（Layer 1）
# ---------------------------------------------------------------------------

def _rerank_query(theme: str, concept: str, scope: dict) -> str:
    """精排用的周查询：合并概念 + scope card 的 covers/aliases，把"本周
    这个子题"完整摆给 cross-encoder，而不是让它对着一个短语猜。"""
    covers = _scope_items(scope, "covers", 4)
    aliases = _scope_items(scope, "aliases", 2)
    parts = [concept or theme]
    if covers:
        parts.append("; ".join(covers))
    if aliases:
        parts.append("also known as " + ", ".join(aliases))
    return " — ".join(parts)


def _rerank_filter(query: str, candidates: list[dict], limit: int) -> list[dict]:
    """对候选池做 cross-encoder 精排：对照 ``query`` 逐个打分，低于阈值的
    过滤（伞级/兄弟漂移在这里死掉，不必等 LLM 判），其余按相关度降序、
    截断到 ``limit``。Jina 不可用、打分失败或阈值全灭（多半是打分异常
    而非池子全废）时保持原序截断，让下游 LLM 兜底。永不抛异常。"""
    if not candidates:
        return []
    scores = None
    if jina.available():
        docs = [
            f"{c.get('title', '')} — {(c.get('content') or '')[:_RERANK_DOC_CHARS]}"
            for c in candidates
        ]
        scores = jina.rerank(query, docs)
    if scores is None:
        return candidates[:limit]
    kept = [(s, c) for s, c in zip(scores, candidates) if s >= _RERANK_THRESHOLD]
    if not kept:
        return candidates[:limit]
    kept.sort(key=lambda p: p[0], reverse=True)
    return [c for _s, c in kept[:limit]]


def _enrich_week(
    week: dict, tasks: list[dict], topic: str, budget: _Budget, used: _UsedUrls
) -> int:
    """Curate one week's linkable tasks in place. Returns the number that ended
    up with a real link. Every linkable task is finalised to a verified URL or
    None, so the generator's placeholder guesses never leak through. ``used``
    keeps any one link from being claimed by two tasks across the whole plan."""
    theme = _week_theme(week)
    scope = _week_scope(week)
    concept = _clean_concept(theme, topic)
    # 任务优先建池（多视角 scope 注入查询 + RRF 共识 + 权威先验），再过
    # 周级 cross-encoder 精排：对照 scope card 打分，漂移候选在 LLM 之前
    # 就被滤掉，剩下的按相关度降序交给分配模型。
    pool = _gather_for_week_tasks(tasks, concept, scope)
    pool = _rerank_filter(_rerank_query(theme, concept, scope), pool, _WEEK_POOL_LIMIT)
    by_url = {c["url"]: c for c in pool}
    assigned = _assign_from_pool(theme, topic, tasks, pool, scope)
    # contrastive judge over the picks: umbrella/sibling drift the lexical guard
    # below can't see gets dropped here (those tasks fall through to fallback)
    assigned = _verify_assigned(assigned, by_url, theme, topic, scope)

    distinctive = _distinctive_tokens(theme, topic, scope)
    scope_brief = _scope_brief(theme, topic, scope) if scope else ""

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
            cand = _targeted_fallback(task, concept, budget, scope, scope_brief)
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
