"""失败的运行后来怎么样了（运行列表、MCP 的 project_status 用）：只读存着的运行。

运行按 id 从旧到新看；测试 id 为空的那一项（测试之外的执行）不看。
- 有失败的运行（status tests_failed）：结果是 failed / error 的测试 t，往后找第一次能说明它好了的运行 L——L 里 t 通过了；
  或者 L 是全都通过了的全量运行（status ok，收集到了测试、存着每个测试的结果），里面已经没有 t（删了或改名了；有失败的全量
  可能是 -x 停在半路，没跑到的不能当删了）；或者 t 是收集出错的文件、目录（id 里没有 ::），L 跑完了、里面有这个路径下的
  测试。L 里 t 又失败了接着往后找；找不到就是还没过。
  after：都好了 {"state": "fixed", "by": 让最后一个失败的测试好起来的那次运行}；还有没好的 {"state": "open", "open":
  [最多 20 个，按 id 排], "open_count": N}。
- 没跑成的运行（error / timeout / cancelled）：后来有一次跑完了（ok / tests_failed）的全量运行，或者和它同一种（全量、
  只跑一条线、命令行的部分运行）、命令一样、跑的是同一条线的运行 → {"state": "ran", "by": 那次}；没有 → {"state": "open"}。
  只比命令不够：平台上只跑一条线时存的命令和全量的一样。
现在还没过的测试：所有有失败的运行里还没过的，按测试 id 去重、记最近一次失败的运行，按运行从新到旧、同一次按测试 id 排，
最多 50 个，另给总数、这些测试分布在几次运行里（按全部的算，不只列出来的）。运行存下之后不再变：按（库，项目，运行 id 的列表）缓存最近几份结果。

只导入 store、merged（MCP 进程也用它：不能带进测试运行器）。
"""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass, field

from .merged import run_kind
from .store import Store

FAILED = ("failed", "error")
FINISHED = ("ok", "tests_failed")
NOT_RUN = ("error", "timeout", "cancelled")
MAX_OPEN = 20  # 一次运行的 after 里最多列几个还没过的测试
MAX_STILL = 50  # 现在还没过的测试最多列几个
_CACHE_SIZE = 16


@dataclass
class Followups:
    after: dict[int, dict] = field(default_factory=dict)  # 运行 id → 后来怎么样了（只有有失败的、没跑成的运行）
    still_failing: list[dict] = field(default_factory=list)  # [{"test", "run"}]，最多 MAX_STILL 个
    count: int = 0  # 现在还没过的测试一共几个
    runs: int = 0  # 它们（全部，不只列出来的）最近一次失败分布在几次运行里


def _settles(t: str, run: dict, results: dict[str, str]) -> bool:
    """运行 run（结果 results：测试 id → 结果）说明失败过的测试 t 好了。"""
    if results.get(t) == "passed":
        return True
    if t in results:
        return False  # 又失败了（或者跳过了）：接着往后找
    if run["status"] not in FINISHED:
        return False
    if run["status"] == "ok" and run_kind(run) == "full" and results and (run.get("summary") or {}).get("tests", 0) > 0:
        return True  # 全都通过了的全量运行里已经没有这个测试
    return "::" not in t and any(x.startswith((t + "::", t + "/")) for x in results)


def _reruns(run: dict, later: dict) -> bool:
    """later 跑完了、跑到了没跑成的 run 要跑的测试：later 是全量的；或者两次同一种、命令一样、跑的是同一条线（都不是只跑
    一条线时两边都是空）。"""
    if later["status"] not in FINISHED:
        return False
    kind = run_kind(later)
    return kind == "full" or (kind == run_kind(run) and later.get("command") == run.get("command")
                              and (later.get("scope") or {}).get("line") == (run.get("scope") or {}).get("line"))


def followups(runs: list[dict], outcomes: dict[int, list[tuple[str, str]]]) -> Followups:
    """runs：list_runs 的形状（新的在前）；outcomes：运行 id → [(测试 id, 结果)]（没有的运行当作没有每个测试的结果）。"""
    ordered = sorted(runs, key=lambda r: r["id"])
    results = {rid: {t: o for t, o in pairs if t} for rid, pairs in outcomes.items()}
    out = Followups()
    newest: dict[str, int] = {}  # 还没过的测试 → 最近一次失败的运行
    for i, run in enumerate(ordered):
        later = ordered[i + 1:]
        if run["status"] in NOT_RUN:
            by = next((r["id"] for r in later if _reruns(run, r)), None)
            out.after[run["id"]] = {"state": "open"} if by is None else {"state": "ran", "by": by}
            continue
        if run["status"] != "tests_failed":
            continue
        failing = sorted(t for t, o in results.get(run["id"], {}).items() if o in FAILED)
        if not failing:
            continue
        fixed_by, still = 0, []
        for t in failing:
            by = next((r["id"] for r in later if _settles(t, r, results.get(r["id"], {}))), None)
            if by is None:
                still.append(t)
                newest[t] = run["id"]
            else:
                fixed_by = max(fixed_by, by)
        out.after[run["id"]] = ({"state": "fixed", "by": fixed_by} if not still else
                                {"state": "open", "open": still[:MAX_OPEN], "open_count": len(still)})
    rows = sorted(newest.items(), key=lambda x: (-x[1], x[0]))
    out.still_failing = [{"test": t, "run": r} for t, r in rows[:MAX_STILL]]
    out.count = len(rows)
    out.runs = len({r for _, r in rows})
    return out


_cache: OrderedDict[tuple, Followups] = OrderedDict()
_cache_lock = threading.Lock()


def followups_for(store: Store, project_id: str, runs: list[dict]) -> Followups:
    """followups，每个测试的结果从库里取（只取最早一次有失败、没跑成的运行起的）；运行列表不变时用缓存。"""
    key = (str(store.path), project_id, tuple(r["id"] for r in runs))
    with _cache_lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
            return hit
    start = min((r["id"] for r in runs if r["status"] == "tests_failed" or r["status"] in NOT_RUN), default=None)
    ids = [] if start is None else [r["id"] for r in runs if r["id"] >= start]
    found = followups(runs, store.run_outcomes(project_id, ids) if ids else {})
    with _cache_lock:
        _cache[key] = found
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
    return found
