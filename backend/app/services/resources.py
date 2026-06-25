"""Web-search–grounded learning resources.

Two jobs, one search engine (Tavily), straight out of Matt Pocock's /teach
skill:

1. ``research_topic`` — before a plan is written, one search gives the model a
   real, current understanding of the topic (teach: "never trust your parametric
   knowledge"). The answer + sources are fed into plan generation so the plan is
   grounded in what the topic actually is, not what the model half-remembers.

2. ``enrich_plan_resources`` — after the plan exists, the few tasks the
   generator anchored with a link get that single link verified against real,
   fetched page text: DeepSeek picks the best on-topic page (or none), so each
   task carries at most ONE real, clickable URL as its sub-text. Links stay
   sparse and high-trust on purpose — the study sheet is guidance, not an
   exhaustive link dump — and each reading lives on its own task so the learner
   can check it off individually (no bundled "watch all of these" lists).

Both are best-effort: any failure leaves the plan untouched, so resource
grounding can never block or break plan creation. When no Tavily key is set,
callers fall back to the keyless link-checker in ``resource_check``.
"""
from concurrent.futures import ThreadPoolExecutor

from . import deepseek, tavily

_MAX_ENRICH = 12  # cap searches per plan (bounds latency and cost)
_WORKERS = 6  # concurrent task enrichments
_CANDIDATES = 8  # pages pulled per task search


def research_topic(goal: str, mission: dict | None = None) -> dict:
    """One grounding search on the goal. Returns ``{answer, results}`` (empty if
    Tavily is unavailable). The answer deepens the model's understanding; the
    results are real URLs the plan can cite."""
    if not tavily.available():
        return {"answer": "", "results": []}
    why = (mission or {}).get("why") or ""
    query = f"{goal}. {why}".strip().rstrip(".")
    query = f"{query} — overview, key concepts, and best learning resources"
    return tavily.search(query, max_results=_CANDIDATES, include_answer=True)


def _wants_resource(task: dict) -> bool:
    # Only verify the links the generator deliberately chose to attach. We never
    # add a link to a task the generator left bare — links stay sparse on purpose.
    return bool(str(task.get("resource_url") or "").strip())


def _task_query(task: dict, topic: str) -> str:
    title = str(task.get("title") or "").strip()
    desc = str(task.get("description") or "").strip()
    anchor = title or desc
    base = f"{anchor} {topic}".strip() if topic else anchor
    return f"{base} — best tutorial, guide, or in-depth article"[:380]


def _task_brief(task: dict) -> str:
    title = str(task.get("title") or "").strip()
    desc = str(task.get("description") or "").strip()
    return f"{title} — {desc}" if desc else title


def _choose_one(task: dict, topic: str) -> str | None:
    """Search for one task and pick the single best real, on-topic URL from the
    fetched page text — or None if nothing good turns up. Never raises."""
    result = tavily.search(_task_query(task, topic), max_results=_CANDIDATES)
    candidates = [
        {"index": i, "url": r["url"], "excerpt": r.get("content", "")}
        for i, r in enumerate(result.get("results", []))
        if r.get("content")  # only offer pages we actually got text from
    ]
    if not candidates:
        return None
    try:
        pick = deepseek.choose_resource(_task_brief(task), candidates)
    except Exception:
        return None
    idx = pick.get("index")
    if idx is None or not (0 <= idx < len(candidates)):
        return None
    return candidates[idx]["url"]


def enrich_plan_resources(data: dict, topic: str = "") -> dict:
    """Ground each linked task in a freshly generated plan against the live web.
    For every task the generator anchored with a ``resource_url``, replace that
    (possibly hallucinated) link with the single best real, on-topic page found
    via search — or drop it if nothing good exists. Never bundles multiple
    resources onto a task: one task, at most one link. Mutates ``data`` in place
    and returns ``{"enriched"}`` for logging.

    No-op (returns zero) when Tavily is unavailable, so the caller can fall back
    to the keyless link-checker."""
    stats = {"enriched": 0}
    if not tavily.available():
        return stats

    tasks = [
        t
        for w in data.get("weeks", [])
        for t in (w.get("tasks") or [])
        if isinstance(t, dict) and _wants_resource(t)
    ][:_MAX_ENRICH]
    if not tasks:
        return stats

    with ThreadPoolExecutor(max_workers=_WORKERS) as pool:
        chosen = list(pool.map(lambda t: (t, _choose_one(t, topic)), tasks))

    for task, url in chosen:
        # a verified link replaces the generator's guess; None drops it (the
        # task keeps its description, so the learner still knows what to do)
        task["resource_url"] = url
        task.pop("resources", None)  # never carry a bundled list
        if url:
            stats["enriched"] += 1

    return stats
