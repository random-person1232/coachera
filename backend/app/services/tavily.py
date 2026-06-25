"""Tavily web-search client.

One Tavily search returns BOTH a grounding `answer` (so the model understands a
topic in depth instead of leaning on memory) AND a ranked list of real source
pages with plain-text content snippets (so we can curate genuine, high-quality
learning materials). That satisfies the two things Matt Pocock's /teach skill
asks for — "never trust your parametric knowledge" and "find high-quality
resources" — in a single round of search.

The key lives in backend/.env (git-ignored). Best-effort by design: any failure
returns an empty result, so search can never block plan creation or a coaching
turn.
"""
import os
from pathlib import Path
from urllib.parse import urlparse

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

_ENDPOINT = "https://api.tavily.com/search"
# Search calls go to a third party and the LLM curation behind them is slower
# than the fetch, so we allow a generous read window but a short connect.
_TIMEOUT = httpx.Timeout(20.0, connect=6.0)
_MAX_SNIPPET = 1200  # chars of page content handed to the model per result

# Hosts whose links are videos — so a result can be tagged a "watch" vs a
# "read" at a glance, both for the curator and for the learner in the UI.
_VIDEO_HOSTS = (
    "youtube.com",
    "youtu.be",
    "vimeo.com",
    "ted.com",
    "dailymotion.com",
    "twitch.tv",
)


def available() -> bool:
    """True if a Tavily key is configured. Callers fall back to keyless search
    (or skip enrichment) when this is False, so the app still runs without it."""
    return bool(os.environ.get("TAVILY_API_KEY"))


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def media_type(url: str) -> str:
    """'video' for known video hosts, else 'article'."""
    host = _host(url)
    return (
        "video"
        if any(host == h or host.endswith("." + h) for h in _VIDEO_HOSTS)
        else "article"
    )


def search(
    query: str,
    *,
    max_results: int = 6,
    include_answer: bool = True,
    topic: str = "general",
    search_depth: str = "advanced",
    include_domains: list[str] | None = None,
) -> dict:
    """Run one Tavily search. Returns ``{"answer": str, "results": [...]}`` where
    each result is ``{title, url, content, source, media_type}``. Never raises;
    returns empty data on any failure or when no key is set."""
    key = os.environ.get("TAVILY_API_KEY")
    if not key or not query.strip():
        return {"answer": "", "results": []}
    payload: dict = {
        "api_key": key,
        "query": query.strip()[:380],
        "search_depth": search_depth,
        "include_answer": include_answer,
        "max_results": max(1, min(max_results, 10)),
        "topic": topic,
    }
    if include_domains:
        payload["include_domains"] = include_domains
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            resp = client.post(_ENDPOINT, json=payload)
    except httpx.HTTPError:
        return {"answer": "", "results": []}
    if resp.status_code != 200:
        return {"answer": "", "results": []}
    try:
        data = resp.json()
    except ValueError:
        return {"answer": "", "results": []}

    results: list[dict] = []
    for r in data.get("results", []):
        url = str(r.get("url") or "").strip()
        if not url.startswith(("http://", "https://")):
            continue
        results.append(
            {
                "title": str(r.get("title") or "").strip(),
                "url": url,
                "content": str(r.get("content") or "").strip()[:_MAX_SNIPPET],
                "source": _host(url),
                "media_type": media_type(url),
            }
        )
    return {"answer": str(data.get("answer") or "").strip(), "results": results}
