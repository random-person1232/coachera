"""验证精度修复流水线（Layer 0/1/3）是否端到端生效。

对一个 niche 主题（父类漂移高发区）跑完整的新检索链路，逐层打印：

  ① _task_queries        —— scope 注入 + 多视角查询长什么样
  ② _gather_for_week_tasks —— RRF 融合 + 权威先验后的池子（含 YouTube 候选）
  ③ _rerank_filter        —— cross-encoder 精排砍掉了谁、留下了谁

判据与 verify_recall_fix.py 相同（手写 DEDICATED/GENERIC/OFF 标记，
独立于流水线内部逻辑，避免自证）。纯检索层，零 DeepSeek。

运行：  cd backend && python verify_precision_fix.py
"""
import io
import sys
from pathlib import Path

try:  # 让 Windows 控制台能正常输出中文
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.services import jina, resources, tavily, youtube  # noqa: E402

NICHE = {
    "name": "数据库 · PostgreSQL VACUUM（父类=泛 Postgres 调优）",
    "goal": "PostgreSQL performance tuning",
    "theme": "VACUUM and autovacuum",
    "scope": {
        "covers": ["how VACUUM reclaims dead tuples", "autovacuum tuning", "table bloat"],
        "excludes": ["PostgreSQL performance tuning in general", "indexing", "query planning"],
        "aliases": ["autovacuum", "vacuuming"],
    },
    "dedicated": ("vacuum", "autovacuum", "bloat", "dead tuple", "dead tuples"),
    "parent": ("postgres", "postgresql", "performance", "tuning", "database"),
    "tasks": [
        {
            "title": "Watch an introduction to how VACUUM works in PostgreSQL",
            "description": "What VACUUM does and why it exists.",
            "kind": "study",
            "resource_url": "https://example.com/x",
        },
        {
            "title": "Read a deep-dive on autovacuum tuning and table bloat",
            "description": "How to tune autovacuum to control bloat.",
            "kind": "study",
            "resource_url": "https://example.com/x",
        },
    ],
}


def label(title: str) -> str:
    t = (title or "").lower()
    if any(m in t for m in NICHE["dedicated"]):
        return "DEDICATED"
    if any(m in t for m in NICHE["parent"]):
        return "GENERIC"
    return "OFF"


def show_pool(tag: str, pool: list[dict]) -> None:
    c = {"DEDICATED": 0, "GENERIC": 0, "OFF": 0}
    for p in pool:
        c[label(p.get("title", ""))] += 1
    total = sum(c.values()) or 1
    print(f"\n  {tag}: {len(pool)} 条  {c}  专门占比 {c['DEDICATED'] / total:.0%}")
    for p in pool:
        mark = {"DEDICATED": "★", "GENERIC": "≈", "OFF": "✗"}[label(p.get("title", ""))]
        auth = resources._authority(p.get("source", ""))
        yt = "▶" if p.get("source") == "youtube.com" else " "
        print(f"    {mark}{yt} [{auth:>3.1f}] {p.get('title', '')[:66]}  ({p.get('source', '')})")


def main() -> None:
    if not tavily.available():
        print("没有 TAVILY_API_KEY，无法测检索。")
        return
    print(f"Jina 精排可用：{jina.available()}   YouTube 检索可用：{youtube.available()}")
    print(f"\n■ {NICHE['name']}")

    theme, goal, scope = NICHE["theme"], NICHE["goal"], NICHE["scope"]
    concept = resources._clean_concept(theme, goal)

    print("\n① scope 注入的多视角查询：")
    for i, task in enumerate(NICHE["tasks"]):
        media = resources._task_media(task)
        print(f"  任务{i}（media={media}）：")
        for q in resources._task_queries(task, concept, scope):
            print(f"    · {q}")

    pool = resources._gather_for_week_tasks(NICHE["tasks"], concept, scope)
    show_pool("② RRF+权威先验 融合池（精排前）", pool)

    reranked = resources._rerank_filter(
        resources._rerank_query(theme, concept, scope),
        pool,
        resources._WEEK_POOL_LIMIT,
    )
    show_pool("③ cross-encoder 精排后（交给 LLM 分配的池）", reranked)
    kept = {c["url"] for c in reranked}
    cut = [c for c in pool if c["url"] not in kept]
    if cut:
        print(f"\n  精排砍掉 {len(cut)} 条：")
        for c in cut:
            print(f"    − {c.get('title', '')[:66]}  ({c.get('source', '')})")


if __name__ == "__main__":
    main()
