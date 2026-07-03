"""Jina Reranker 客户端（cross-encoder 精排）。

检索层（Tavily / YouTube）解决"查得到"，但排序只反映搜索引擎自己的相关性；
cross-encoder 对每个 (查询, 文档) 配对单独打分，是工业 RAG 中检索与 LLM
分配之间标准的精排层。本项目用它把每周的候选池对照 scope card 打分：
低于阈值的伞级/兄弟主题漂移直接过滤掉，其余按相关度重排后再交给 LLM 分配，
LLM 面对的池子因此更小、更准。

key 放在 backend/.env（git 忽略）。尽力而为：任何失败返回 None，
调用方保持原有排序继续——精排层永远不能阻塞或破坏计划生成。
"""
import os
from pathlib import Path

import httpx
from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent.parent / ".env")

_ENDPOINT = "https://api.jina.ai/v1/rerank"
_MODEL = "jina-reranker-v2-base-multilingual"
_TIMEOUT = httpx.Timeout(20.0, connect=6.0)
_MAX_DOC_CHARS = 600  # 每个候选送去打分的字符数（标题+摘要足以判主题）
_MAX_QUERY_CHARS = 1000


def available() -> bool:
    """已配置 JINA_API_KEY 时为 True；False 时调用方跳过精排、保持原排序。"""
    return bool(os.environ.get("JINA_API_KEY"))


def rerank(query: str, documents: list[str]) -> list[float] | None:
    """对 ``documents`` 逐个按与 ``query`` 的相关度打分（cross-encoder）。

    返回与 ``documents`` 对齐的分数列表（0~1，越高越相关）。任何失败、
    未配 key 或响应不含任何有效分数时返回 None——调用方保持原排序。
    永不抛异常。"""
    key = os.environ.get("JINA_API_KEY")
    if not key or not query.strip() or not documents:
        return None
    payload = {
        "model": _MODEL,
        "query": query.strip()[:_MAX_QUERY_CHARS],
        "documents": [(d or "")[:_MAX_DOC_CHARS] for d in documents],
        "top_n": len(documents),
        "return_documents": False,
    }
    try:
        with httpx.Client(timeout=_TIMEOUT) as client:
            resp = client.post(
                _ENDPOINT,
                json=payload,
                headers={"Authorization": f"Bearer {key}"},
            )
    except httpx.HTTPError:
        return None
    if resp.status_code != 200:
        return None
    try:
        results = resp.json().get("results") or []
    except ValueError:
        return None
    scores = [0.0] * len(documents)
    scored = 0
    for r in results:
        try:
            idx = int(r["index"])
            score = float(r["relevance_score"])
        except (KeyError, ValueError, TypeError):
            continue
        if 0 <= idx < len(scores):
            scores[idx] = score
            scored += 1
    return scores if scored else None
