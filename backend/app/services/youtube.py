"""YouTube Data API v3 客户端 —— watch 任务的专用视频检索。

Tavily 检索视频靠网页快照，拿不到频道、播放量、时长这些质量信号；
YouTube 官方 API 直接给出元数据，可以按"搜索相关度 + 社区共识（播放量）"
混合排序，并过滤掉 Shorts 碎片和无人问津的上传。返回的候选与 Tavily
结果同构（title / url / content / source / media_type），直接汇入周候选池
参与 RRF 融合、精排与 LLM 分配；content 里带上频道、播放量、时长，
让 LLM 分配时也能看到这些质量信号。

key 放在 backend/.env（git 忽略）。尽力而为：任何失败返回空列表，
视频检索永远不能阻塞或破坏计划生成。
"""
import math
import os
import re
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

_SEARCH_ENDPOINT = "https://www.googleapis.com/youtube/v3/search"
_VIDEOS_ENDPOINT = "https://www.googleapis.com/youtube/v3/videos"
_TIMEOUT = httpx.Timeout(10.0, connect=5.0)
_SEARCH_RESULTS = 8  # 搜索页取的候选数（拿到元数据后再过滤、重排）
_MIN_VIEWS = 1_000  # 播放量下限：低于此没有可依赖的社区共识信号
_MIN_MINUTES = 4  # 过滤 Shorts / 碎片剪辑
_MAX_MINUTES = 300  # 过滤超长直播录像（学习任务消化不了）
_MAX_DESC = 400  # 描述截断长度（进入候选 content 的部分）

_DURATION_RE = re.compile(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?")


def available() -> bool:
    """已配置 YOUTUBE_API_KEY 时为 True；False 时视频检索退回纯 Tavily。"""
    return bool(os.environ.get("YOUTUBE_API_KEY"))


def _minutes(iso_duration: str) -> int:
    """ISO-8601 时长（如 PT1H20M13S）转分钟数；解析不了返回 0。"""
    m = _DURATION_RE.fullmatch((iso_duration or "").strip())
    if not m:
        return 0
    hours, minutes, seconds = (int(g) if g else 0 for g in m.groups())
    return hours * 60 + minutes + (1 if seconds >= 30 else 0)


def _score(rank: int, views: int) -> float:
    """相关度（搜索名次）与社区共识（播放量）的混合分：名次项在头部
    仍占主导，播放量项让"大家都在看的那一部"从相近候选里浮出来。"""
    return 1.0 / (rank + 2) + 0.12 * math.log10(views + 1)


def search_videos(query: str, *, limit: int = 5) -> list[dict]:
    """搜 YouTube 并按 相关度+播放量 混合排序，返回至多 ``limit`` 个候选。

    每个候选 ``{title, url, content, source, media_type, channel, views,
    minutes}``，与 Tavily 结果同构。过滤 Shorts（<4 分钟）、超长直播和
    低播放量（<1000）的上传。永不抛异常；失败返回 []。"""
    key = os.environ.get("YOUTUBE_API_KEY")
    if not key or not query.strip():
        return []
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            resp = client.get(
                _SEARCH_ENDPOINT,
                params={
                    "part": "snippet",
                    "q": query.strip()[:200],
                    "type": "video",
                    "maxResults": _SEARCH_RESULTS,
                    "relevanceLanguage": "en",
                    "key": key,
                },
            )
            if resp.status_code != 200:
                return []
            items = resp.json().get("items") or []
            ids = [
                str((it.get("id") or {}).get("videoId") or "").strip()
                for it in items
                if isinstance(it, dict)
            ]
            ids = [i for i in ids if i]
            if not ids:
                return []
            # 第二跳拿统计与时长：search 端点不返回 viewCount/duration
            resp = client.get(
                _VIDEOS_ENDPOINT,
                params={
                    "part": "snippet,statistics,contentDetails",
                    "id": ",".join(ids),
                    "key": key,
                },
            )
            if resp.status_code != 200:
                return []
            details = resp.json().get("items") or []
    except (httpx.HTTPError, ValueError):
        return []

    by_id = {str(d.get("id") or ""): d for d in details if isinstance(d, dict)}
    scored: list[tuple[float, dict]] = []
    for rank, vid in enumerate(ids):  # rank 保留 search 端点的相关度名次
        d = by_id.get(vid)
        if not d:
            continue
        snippet = d.get("snippet") or {}
        stats = d.get("statistics") or {}
        try:
            views = int(stats.get("viewCount") or 0)
        except (ValueError, TypeError):
            views = 0
        minutes = _minutes((d.get("contentDetails") or {}).get("duration", ""))
        if views < _MIN_VIEWS or not (_MIN_MINUTES <= minutes <= _MAX_MINUTES):
            continue
        title = str(snippet.get("title") or "").strip()
        channel = str(snippet.get("channelTitle") or "").strip()
        desc = str(snippet.get("description") or "").strip()[:_MAX_DESC]
        content = (
            f"YouTube video by {channel} · {views:,} views · {minutes} min"
            + (f" — {desc}" if desc else "")
        )
        scored.append(
            (
                _score(rank, views),
                {
                    "title": title,
                    "url": f"https://www.youtube.com/watch?v={vid}",
                    "content": content,
                    "source": "youtube.com",
                    "media_type": "video",
                    "channel": channel,
                    "views": views,
                    "minutes": minutes,
                },
            )
        )
    scored.sort(key=lambda p: p[0], reverse=True)
    return [c for _s, c in scored[:limit]]
