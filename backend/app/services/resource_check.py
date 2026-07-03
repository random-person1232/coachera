"""Resource grounding: fetch each AI-suggested resource_url from the live web
and have DeepSeek confirm it is real and on-topic. Links that turn out to be
dead, internal, off-topic, or low quality are not just dropped — we first try to
replace them with a real one found via web search.

This is teach's "never trust your parametric knowledge" rule made concrete:
- the plan generator *proposes* links from memory (and can hallucinate them);
- the live web *disposes* — we fetch each URL and judge the text it actually
  serves, not what the model imagined it contained;
- when a link is bad we search the web for replacements, fetch the candidates,
  and let the model pick the best from real page text — a grounded link, never
  another invented one.

Best-effort by design: any failure leaves the original link untouched (or simply
nulled), so resource grounding can never block or break plan creation.
"""
import ipaddress
import socket
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qs, unquote, urlparse

import httpx
from lxml import html as lxml_html

from . import deepseek

# A real browser UA — many reputable sites (docs, YouTube) 403 unknown bots,
# and a false 403 must not be mistaken for "the page doesn't exist".
_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
_TIMEOUT = httpx.Timeout(8.0, connect=5.0)
_MAX_BYTES = 1_000_000  # never read more than ~1 MB of a page
_MAX_EXCERPT = 1500  # chars of page text handed to the model
_FETCH_WORKERS = 8
_LLM_CHUNK = 10  # resources judged per DeepSeek call

# Replacement search (find a real link when the AI's link doesn't check out).
_DDG_URL = "https://html.duckduckgo.com/html/"  # keyless HTML search endpoint
_SEARCH_CANDIDATES = 4  # candidate links fetched per bad resource
_MAX_REPLACEMENTS = 24  # cap search+judge cycles per plan (bounds latency/cost)

# How a fetch turned out — internal to this module.
_DEAD = "dead"  # unresolvable / 404 / internal target -> drop without asking the LLM
_BLOCKED = "blocked"  # 403 / 429 / timeout -> reachable-but-unreadable; LLM judges by URL
_OK = "ok"  # real content fetched -> LLM judges the content


def _host_disposition(host: str) -> bool | None:
    """True if the host resolves to a public IP, False if it points at a
    private/loopback/link-local address (an SSRF target — never a real learning
    resource), None if it does not resolve at all (almost certainly invented)."""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        return None
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            continue
        if (
            ip.is_private
            or ip.is_loopback
            or ip.is_link_local
            or ip.is_reserved
            or ip.is_multicast
            or ip.is_unspecified
        ):
            return False
    return True


def _extract(html_text: str) -> str:
    """Title + meta description + visible text, squeezed to one short string."""
    try:
        doc = lxml_html.fromstring(html_text)
    except Exception:
        return ""
    for bad in doc.xpath("//script | //style | //noscript | //template"):
        parent = bad.getparent()
        if parent is not None:
            parent.remove(bad)
    title = (doc.findtext(".//title") or "").strip()
    desc = (doc.xpath("string(//meta[@name='description']/@content)") or "").strip()
    # itertext() (not text_content()) so adjacent block elements stay separated
    # by a space instead of mashing into "Hello3.14159"; read from <body> to skip
    # the head/title/meta we already captured above.
    bodies = doc.xpath("//body")
    root = bodies[0] if bodies else doc
    text = " ".join(frag.strip() for frag in root.itertext() if frag and frag.strip())
    parts = [p for p in (title, desc, text) if p]
    return " — ".join(parts)[:_MAX_EXCERPT]


def _fetch(url: str) -> tuple[str, str]:
    """Fetch one URL safely. Returns (disposition, excerpt). Never raises.

    Note: the SSRF guard resolves the host up front; it does not defend against
    DNS-rebinding, which is out of scope for fetching model-suggested public
    learning links in this app.
    """
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return _DEAD, ""
    public = _host_disposition(parsed.hostname)
    if public is None:  # host does not resolve
        return _DEAD, ""
    if public is False:  # internal/loopback target — refuse and treat as invalid
        return _DEAD, ""
    try:
        with httpx.Client(
            follow_redirects=True,
            timeout=_TIMEOUT,
            headers={"User-Agent": _UA},
            max_redirects=5,
        ) as client:
            resp = client.get(url)
    except httpx.HTTPError:
        return _BLOCKED, ""  # transient/refused — do NOT claim the page is fake

    code = resp.status_code
    if code in (404, 410):
        return _DEAD, ""
    if code in (401, 403, 405, 406, 429) or code >= 500:
        return _BLOCKED, ""
    if code >= 400:
        return _DEAD, ""

    ctype = resp.headers.get("content-type", "")
    if "html" not in ctype and "text" not in ctype:
        # a real non-HTML resource (PDF, etc.): it exists, but we can't excerpt it
        return _OK, ""
    return _OK, _extract(resp.text[:_MAX_BYTES])


def _task_brief(task: dict) -> str:
    title = str(task.get("title") or "").strip()
    desc = str(task.get("description") or "").strip()
    return f"{title} — {desc}" if desc else title


def _ddg_unwrap(href: str) -> str:
    """DuckDuckGo wraps organic results as //duckduckgo.com/l/?uddg=<encoded>;
    pull out the real target. Returns "" for anything we can't unwrap, including
    DDG's own ad/infra links (e.g. /y.js?ad_domain=...) which are not results."""
    if href.startswith("//"):
        href = "https:" + href
    try:
        parsed = urlparse(href)
    except ValueError:
        return ""
    if parsed.netloc.endswith("duckduckgo.com"):
        if parsed.path.startswith("/l/"):
            target = parse_qs(parsed.query).get("uddg", [""])[0]
            # recurse: ads are /l/ redirects whose target is itself a DDG ad link
            # (//duckduckgo.com/y.js?ad_domain=...), so re-check the unwrapped URL
            return _ddg_unwrap(unquote(target)) if target else ""
        return ""  # ad / tracking / infra link, not an organic result
    return href


def _web_search(query: str, n: int) -> list[str]:
    """Return up to n result URLs from a keyless web search. Never raises."""
    try:
        with httpx.Client(
            follow_redirects=True, timeout=_TIMEOUT, headers={"User-Agent": _UA}
        ) as client:
            resp = client.get(_DDG_URL, params={"q": query})
    except httpx.HTTPError:
        return []
    if resp.status_code != 200:
        return []
    try:
        doc = lxml_html.fromstring(resp.text)
    except Exception:
        return []
    hrefs = doc.xpath("//a[contains(@class, 'result__a')]/@href")
    if not hrefs:  # markup drift fallback: any DDG redirect link
        hrefs = doc.xpath("//a[contains(@href, 'uddg=')]/@href")
    urls: list[str] = []
    for href in hrefs:
        target = _ddg_unwrap(href)
        if target.startswith(("http://", "https://")) and target not in urls:
            urls.append(target)
        if len(urls) >= n:
            break
    return urls


def _build_query(task: dict, topic: str) -> str:
    anchor = str(task.get("title") or task.get("description") or "").strip()
    query = f"{anchor} {topic}".strip() if topic else anchor
    if query:
        query = f"{query} best recommended tutorial or guide"
    return query[:200]


def _find_replacement(task: dict, topic: str) -> str | None:
    """Search the web for a real resource for this task, fetch the candidates,
    and let DeepSeek pick the best from their actual content. None if no good
    grounded link is found."""
    query = _build_query(task, topic)
    if not query:
        return None
    candidate_urls = _web_search(query, _SEARCH_CANDIDATES)
    if not candidate_urls:
        return None
    with ThreadPoolExecutor(max_workers=_FETCH_WORKERS) as pool:
        fetched = list(pool.map(lambda u: (u, _fetch(u)), candidate_urls))
    # only offer candidates we could actually read — a link we can't verify is
    # no better than the hallucinated one we're replacing
    usable = [(u, exc) for u, (disp, exc) in fetched if disp == _OK and exc]
    if not usable:
        return None
    items = [
        {"index": i, "url": url, "excerpt": excerpt}
        for i, (url, excerpt) in enumerate(usable)
    ]
    try:
        choice = deepseek.choose_resource(_task_brief(task), items)
    except Exception:
        return None
    idx = choice.get("index")
    if idx is None:
        return None
    try:
        return usable[int(idx)][0]
    except (ValueError, IndexError, TypeError):
        return None


def _drop(task: dict) -> None:
    """Remove an unverified link. The task keeps its (mandatory) description, so
    the learner still knows what to do — teach's "name the resource in the
    description instead of linking a bad one"."""
    task["resource_url"] = None


def vet_plan_resources(data: dict, topic: str = "") -> dict:
    """Verify every task.resource_url in a freshly generated plan against the
    live web + DeepSeek. Links that don't check out are replaced with a real one
    found via web search where possible, and nulled otherwise. Mutates `data` in
    place. `topic` (e.g. the plan goal) sharpens replacement searches. Returns
    {"checked", "replaced", "dropped"} for logging."""
    from .resources import iter_tasks

    tasks = [
        t
        for t in iter_tasks(data)
        if str(t.get("resource_url") or "").strip()
    ]
    stats = {"checked": len(tasks), "replaced": 0, "dropped": 0}
    if not tasks:
        return stats

    # 1. fetch every URL concurrently
    def work(task: dict) -> tuple[dict, tuple[str, str]]:
        return task, _fetch(str(task["resource_url"]).strip())

    with ThreadPoolExecutor(max_workers=_FETCH_WORKERS) as pool:
        fetched = list(pool.map(work, tasks))

    # 2. dead/internal links go straight to the "bad" pile (no LLM call needed);
    #    everything that resolved is queued for a content judgment
    bad: list[dict] = []
    to_judge: list[tuple[dict, str, str]] = []
    for task, (disposition, excerpt) in fetched:
        if disposition == _DEAD:
            bad.append(task)
        else:
            to_judge.append((task, disposition, excerpt))

    # 3. DeepSeek judges the resolved links' content/plausibility in batches
    for start in range(0, len(to_judge), _LLM_CHUNK):
        chunk = to_judge[start : start + _LLM_CHUNK]
        items = [
            {
                "index": i,
                "task": _task_brief(task),
                "url": str(task["resource_url"]).strip(),
                "fetched": disposition == _OK,
                "excerpt": excerpt or "(page reachable but contents unreadable)",
            }
            for i, (task, disposition, excerpt) in enumerate(chunk)
        ]
        try:
            verdicts = deepseek.verify_resources(items)
        except Exception:
            verdicts = {}  # judgment failed — distrust every link in this chunk
        for i, (task, _disposition, _excerpt) in enumerate(chunk):
            verdict = verdicts.get(i)
            # The generator's links are best-effort guesses now (it only FLAGS
            # which tasks want one), so keep a link ONLY when the judge explicitly
            # blessed it. Anything unjudged (call failed / index omitted) or
            # rejected goes to the bad pile to be replaced via search or dropped —
            # a missing link is better than a wrong one.
            if not (verdict and verdict["valid"]):
                bad.append(task)

    # 4. for each bad link, try a grounded replacement (capped), else null it
    replacement_budget = _MAX_REPLACEMENTS
    for task in bad:
        replacement = None
        if replacement_budget > 0:
            replacement_budget -= 1
            replacement = _find_replacement(task, topic)
        if replacement:
            task["resource_url"] = replacement
            stats["replaced"] += 1
        else:
            _drop(task)
            stats["dropped"] += 1

    return stats
