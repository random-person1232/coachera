"""验证 step 1+2+3 的召回修复是否【跨领域普适】（不是只对辩论过拟合）。

对每个 niche 主题，并排对比两个候选池的『专门资源』密度：

  旧路径  resources.gather_recommended(f"{theme} {topic}")            ← 改动前 _enrich_week 的池
  新路径  resources._gather_for_week_tasks(tasks, clean_concept)      ← 改动后 _enrich_week 的池

判据（严格、按 niche 手写、独立于流水线内部逻辑，避免自证）：
  DEDICATED = 标题含该 niche 的专门标记（如 vacuum / tritone / wellens / capitalism）
  GENERIC   = 标题只含父类标记（如 postgres / harmony / ecg / kritik）
  OFF       = 两者都不含

纯 Tavily，零 DeepSeek（召回对比不需要精排）。
运行：  cd backend && python verify_recall_fix.py
"""
import io
import sys
from pathlib import Path

try:  # 让 Windows 控制台能正常输出中文
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
except Exception:
    pass

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.services import resources, tavily  # noqa: E402


def _tasks(*titles_descs: tuple[str, str]) -> list[dict]:
    return [
        {"title": t, "description": d, "kind": "study", "resource_url": "https://example.com/x"}
        for t, d in titles_descs
    ]


# 4 个不同领域的 niche，每个都有一个明确的父类（系统容易漂过去的地方）。
NICHES = [
    {
        "name": "辩论 · Capitalism Kritik（父类=泛 Kritik）",
        "goal": "Kritiks in LD debate",
        "theme": "Capitalism Kritik",
        "dedicated": ("capitalism", "capitalist", "cap k", "cap-k", "capk", "marx", "anti-cap"),
        "parent": ("kritik", "kritiks", " k ", "(k)"),
        "tasks": _tasks(
            ("Watch an introduction to the Capitalism Kritik", "Overview of what the Cap K argues in LD."),
            ("Read a sample Capitalism Kritik shell (the 1NC)", "An actual Cap K shell: link, impact, alternative."),
            ("Learn the Marxist philosophy behind the Cap K", "The critique of capitalism grounding the kritik."),
        ),
    },
    {
        "name": "数据库 · PostgreSQL VACUUM（父类=泛 Postgres 调优）",
        "goal": "PostgreSQL performance tuning",
        "theme": "VACUUM and autovacuum",
        "dedicated": ("vacuum", "autovacuum", "bloat", "dead tuple", "dead tuples"),
        "parent": ("postgres", "postgresql", "performance", "tuning", "database"),
        "tasks": _tasks(
            ("Watch an introduction to how VACUUM works in PostgreSQL", "What VACUUM does and why it exists."),
            ("Read a deep-dive on autovacuum tuning and table bloat", "How to tune autovacuum to control bloat."),
            ("Learn how dead tuples and MVCC drive the need for VACUUM", "The mechanism behind VACUUM."),
        ),
    },
    {
        "name": "乐理 · Tritone substitution（父类=泛和声/和弦替换）",
        "goal": "Jazz harmony",
        "theme": "Tritone substitution",
        "dedicated": ("tritone",),
        "parent": ("harmony", "chord", "chords", "substitution", "reharmoniz", "jazz"),
        "tasks": _tasks(
            ("Watch an introduction to the tritone substitution", "What a tritone sub is and how it sounds."),
            ("Read a guide on using tritone subs over a ii-V-I", "Applying tritone subs in a progression."),
            ("Learn the theory of why the tritone substitution works", "The shared-tritone logic behind it."),
        ),
    },
    {
        "name": "医学 · Wellens syndrome（父类=泛 ECG 判读）",
        "goal": "ECG interpretation",
        "theme": "Wellens syndrome",
        "dedicated": ("wellens", "wellen"),
        "parent": ("ecg", "ekg", "t wave", "t-wave", "st segment", "interpretation"),
        "tasks": _tasks(
            ("Watch an introduction to Wellens syndrome on ECG", "Recognizing the Wellens pattern."),
            ("Read a guide to recognizing Wellens' T-wave patterns", "Type A and B Wellens morphology."),
            ("Learn the clinical significance of Wellens syndrome", "Why Wellens signals critical LAD stenosis."),
        ),
    },
]


def label(title: str, niche: dict) -> str:
    t = (title or "").lower()
    if any(m in t for m in niche["dedicated"]):
        return "DEDICATED"
    if any(m in t for m in niche["parent"]):
        return "GENERIC"
    return "OFF"


def counts(pool: list[dict], niche: dict) -> dict:
    c = {"DEDICATED": 0, "GENERIC": 0, "OFF": 0}
    for p in pool:
        c[label(p.get("title", ""), niche)] += 1
    return c


def pct(c: dict) -> str:
    total = sum(c.values()) or 1
    return f"{c['DEDICATED']}/{total} = {c['DEDICATED'] / total:.0%}"


def run_niche(niche: dict) -> tuple[dict, dict]:
    theme, goal = niche["theme"], niche["goal"]
    concept = resources._clean_concept(theme, goal)
    dist = resources._distinctive_tokens(theme, goal)
    print("\n" + "=" * 82)
    print(f"■ {niche['name']}")
    print("=" * 82)
    print(f"  goal={goal!r}  theme={theme!r}")
    print(f"  旧 focus  : {theme + ' ' + goal!r}")
    print(f"  新 concept: {concept!r}")
    print(f"  niche信号 : {dist}   ← _distinctive_tokens（守卫判据；空=守卫关闭）")

    old_pool = resources.gather_recommended(f"{theme} {goal}".strip())
    new_pool = resources._gather_for_week_tasks(niche["tasks"], concept)
    old_c, new_c = counts(old_pool, niche), counts(new_pool, niche)

    print(f"\n  【旧】宽周级搜索      → {old_c}   专门 {pct(old_c)}")
    print(f"  【新】任务优先窄搜索  → {new_c}   专门 {pct(new_c)}")
    # 列出新池里判定为 DEDICATED 的标题，便于人工核对判据没误判
    ded = [p.get("title", "") for p in new_pool if label(p.get("title", ""), niche) == "DEDICATED"]
    if ded:
        print("     新池命中的专门资源：")
        for t in ded:
            print(f"       ★ {t[:74]}")
    return old_c, new_c


def main() -> None:
    if not tavily.available():
        print("没有 TAVILY_API_KEY，无法测召回。")
        return
    print("跨领域召回验证（旧宽搜 vs 新任务优先窄搜）— 纯 Tavily，零 DeepSeek")

    rows = []
    for niche in NICHES:
        old_c, new_c = run_niche(niche)
        ot, nt = sum(old_c.values()) or 1, sum(new_c.values()) or 1
        rows.append((niche["name"], old_c["DEDICATED"] / ot, new_c["DEDICATED"] / nt))

    print("\n" + "*" * 82)
    print("汇总：专门资源占比  旧 → 新")
    print("*" * 82)
    improved = 0
    for name, old_r, new_r in rows:
        delta = new_r - old_r
        flag = "↑" if delta > 0.02 else ("↓" if delta < -0.02 else "＝")
        if delta > 0.02:
            improved += 1
        print(f"  {flag}  {old_r:>4.0%} → {new_r:>4.0%}   {name}")
    print("*" * 82)
    print(f"  {improved}/{len(rows)} 个 niche 召回提升（>2pt）。")
    print("  注：这是纯召回（池密度）。端到端还有 DeepSeek 分配 + 特异性守卫 + fallback 再补一轮。")


if __name__ == "__main__":
    main()
