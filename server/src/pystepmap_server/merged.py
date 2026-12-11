"""合起来看的测试情况：最近一次全量运行加上它之后的部分运行（只跑一条线的、命令行的），合成每条功能线的测试情况。

merged_view(...) → MergedView（一次有路径的运行都没有时 None）：
- 用哪些运行：最近一次跑完、有路径的全量运行（base），加上它之后所有有路径的运行（partials，新的在前）；还没有全量
  运行时只有 partials。
- 每次运行"执行过的函数"：函数索引里名字非空的测试用过的函数，按 core 的规则放到现在的图上（place_run_functions）。
- 没走到的结局：每次运行照现在的办法叠到现在的图上（调用者给的 uncovered(run_id)），再合——一个结局，base 不列它、
  或者某次执行过这个函数的部分运行不列它：走到了；否则下结论的运行（base；执行过这个函数的部分运行）里有一次确定地
  列它：没走到；下结论的运行都说不准：说不准（added 取任一次为真）；没有下结论的运行（没有 base，部分运行都没执行过
  这个函数）：取最新一次运行列出的那条原样。部分运行没执行的函数不下结论——不然只跑一个文件就把别的线的结局全标成
  "没走到"。
- 每条线：没有一次运行执行过它的入口函数（line_entries）：没有测试走过（none）；最近一次走过它的运行存了这条线的
  指纹、和按现在的源码算的不一样：改过之后没再跑过测试（stale）；其余有测试走过（ok）。
- 走过一条线的测试：每个测试取最新那次运行里的记录，执行过这条线入口函数的。

运行的种类和线的指纹：
- run_kind(run)：全量（scope 为空，平台上点的或命令行全跑的）、只跑一条线的、命令行的部分运行；
- line_print(graph, root, line)：一条线自己的代码的指纹——派发树上每个任务的函数（line_entries），加上这些函数直接
  调用的那一层函数（call_targets，不再往下），按函数 key 排好，读它们在源文件里 line–end_line 的文本，拼起来取 sha1。
  存运行时给它走过的每条线记一个，看的时候按现在的源码再算一遍：不一样就是"改过之后没再跑过测试"。更深处被很多线
  共用的函数（数据库会话、鉴权）改了不算，免得一改满屏标记。

只用图和源文件，不导入 testflows、runner（pystepmap mcp 的进程也用它）。
"""

from __future__ import annotations

import dataclasses
import hashlib
import threading
from collections import OrderedDict
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Literal

from pystepmap.model import FlowLine, ProjectGraph
from pystepmap.query import line_functions
from pystepmap.runpath import Outcome, run_paths_from_json

from .shared import Uncovered, line_entries, place_run_functions, uncovered_of
from .store import Store

KEEP_CLI_RUNS = 50  # 命令行的部分运行：最近一次全量之后最多留几次（testflows 清理时用；到了上限说"更早的已清理"）
_CACHE_SIZE = 4  # 留最近几份合好的结果


def run_kind(run: dict) -> Literal["full", "line", "cli"]:
    """运行的种类：scope 为空是全量；scope 的 kind 是 cli 是命令行的部分运行；其余是只跑一条线的。"""
    scope = run.get("scope")
    if scope is None:
        return "full"
    return "cli" if scope.get("kind") == "cli" else "line"


def line_print(graph: ProjectGraph, root: Path, line: FlowLine, _files: dict[str, list[bytes] | None] | None = None
               ) -> str | None:
    """这条线自己的代码的指纹（sha1 十六进制）；有文件读不了、行号超出文件时 None。_files：同一批调用共用的文件缓存
    （相对路径 → 按行切开的内容，读不了为 None），每个文件只读一次。"""
    files = {} if _files is None else _files
    entries = line_entries(graph, line)
    keys = set(entries)
    for key in entries:
        keys.update(k for k in graph.functions[key].call_targets if k in graph.functions)
    digest = hashlib.sha1()
    for key in sorted(keys):
        fg = graph.functions[key]
        if fg.file not in files:
            try:
                files[fg.file] = (Path(root) / fg.file).read_bytes().splitlines(keepends=True)
            except OSError:
                files[fg.file] = None
        rows = files[fg.file]
        if rows is None or fg.end_line > len(rows):
            return None
        digest.update(key.encode("utf-8") + b"\n")
        digest.update(b"".join(rows[fg.line - 1:fg.end_line]))
    return digest.hexdigest()


def line_prints(graph: ProjectGraph, root: Path, sids: Iterable[str]) -> dict[str, str]:
    """几条线的指纹 {线 sid: 指纹}；图里没有的线、读不了的线不放。"""
    by_sid = {(ln.sid or ln.id): ln for ln in graph.lines}
    files: dict[str, list[bytes] | None] = {}
    out: dict[str, str] = {}
    for sid in sids:
        line = by_sid.get(sid)
        if line is None:
            continue
        value = line_print(graph, root, line, files)
        if value is not None:
            out[sid] = value
    return out


# ---------- 合起来看 ----------

@dataclass(frozen=True)
class LineState:
    state: Literal["none", "stale", "ok"]  # 没有测试走过 / 改过之后没再跑过测试 / 有测试走过
    last_run: int | None  # 最近一次走过它的运行
    missed: int  # 合起来看确定没走到的结局个数


@dataclass(frozen=True)
class _Facts:
    """一次运行放到现在的图上之后用得着的：执行过的函数（图里的 key、函数 sid）、每个测试执行过的函数。"""

    run: dict
    keys: frozenset[str]
    sids: frozenset[str]
    tests: dict[str, frozenset[str]]


class MergedView:
    """一个项目此刻合起来看的测试情况（规则见模块说明）。不是这张图里的功能线时 outcomes / line_state /
    tests_on_line / split_for_run 抛 LookupError。"""

    def __init__(self, graph: ProjectGraph, root: Path, base: dict | None, partials: list[dict],
                 facts: list[_Facts], uncovered: Callable[[int], Uncovered | None]):
        self.base = base
        self.partials = partials
        self.older_pruned = sum(1 for r in partials if run_kind(r) == "cli") >= KEEP_CLI_RUNS
        self._graph, self._root, self._uncovered = graph, Path(root), uncovered
        self._facts = sorted(facts, key=lambda f: f.run["id"], reverse=True)  # 新的在前
        self._lines = {(ln.sid or ln.id): ln for ln in graph.lines}
        self._line_functions = {sid: [graph.functions[k].sid or k for k in line_functions(graph, ln)]
                                for sid, ln in self._lines.items()}
        self._lock = threading.Lock()
        self._done: tuple[dict[tuple[str, str], Outcome], dict[str, list[Outcome]]] | None = None

    @property
    def indexed(self) -> bool:
        """有没有一次运行记下了每个测试执行过的函数（较早的代码存的运行没有；都没有时挑不出走过一条线的测试）。"""
        return bool(self._facts)

    def _merged(self) -> tuple[dict[tuple[str, str], Outcome], dict[str, list[Outcome]]]:
        """合好的没走到的结局（第一次要用时才合：要把每次运行叠到图上；只看线的情况时用不着）：(按结局, 按函数)。"""
        with self._lock:
            if self._done is None:
                merged = self._merge()
                by_function: dict[str, list[Outcome]] = {}
                for o in merged.values():
                    by_function.setdefault(o.function, []).append(o)
                self._done = merged, by_function
            return self._done

    def _merge(self) -> dict[tuple[str, str], Outcome]:
        base_id = None if self.base is None else self.base["id"]
        listed: dict[tuple[str, str], dict[int, Outcome]] = {}  # 结局 -> {运行 id: 这次运行列出的那条}
        judged: list[_Facts] = []
        for f in self._facts:
            found = self._uncovered(f.run["id"])
            if found is None:  # 刚被清理掉：当它不在
                continue
            judged.append(f)
            for o in found.outcomes(None):
                listed.setdefault((o.function, o.node), {})[f.run["id"]] = o
        out: dict[tuple[str, str], Outcome] = {}
        for key, by_run in listed.items():
            deciders = [f.run["id"] for f in judged if f.run["id"] == base_id or key[0] in f.sids]
            if any(rid not in by_run for rid in deciders):  # 有一次下结论的运行走到了它
                continue
            if not deciders:  # 没人下结论：最新一次运行列出的那条原样
                out[key] = by_run[max(by_run)]
                continue
            said = [by_run[rid] for rid in deciders]
            sure = next((o for o in said if not o.uncertain), None)
            out[key] = sure if sure is not None else dataclasses.replace(
                said[0], uncertain=True, added=any(o.added for o in said))
        return out

    def _line(self, line_sid: str) -> FlowLine:
        line = self._lines.get(line_sid)
        if line is None:
            raise LookupError(line_sid)
        return line

    def outcomes(self, line_sid: str | None = None) -> list[Outcome]:
        """合起来没走到的结局（含说不准的）：None 时全部，否则这条线上的。"""
        merged, by_function = self._merged()
        if line_sid is None:
            return list(merged.values())
        self._line(line_sid)
        return [o for f in self._line_functions[line_sid] for o in by_function.get(f, ())]

    def line_state(self, line_sid: str, _files: dict | None = None) -> LineState:
        state, last = self._walked(line_sid, {} if _files is None else _files)
        return LineState(state, last, sum(1 for o in self.outcomes(line_sid) if not o.uncertain))

    def _walked(self, line_sid: str, files: dict) -> tuple[Literal["none", "stale", "ok"], int | None]:
        """(这条线的情况, 最近一次走过它的运行)：不用合没走到的结局。"""
        line = self._line(line_sid)
        entries = line_entries(self._graph, line)
        last = next((f.run for f in self._facts if f.keys & entries), None)
        if last is None:
            return "none", None
        saved = (last.get("summary") or {}).get("line_prints") or {}
        if line_sid in saved:
            now = line_print(self._graph, self._root, line, files)
            if now is not None and now != saved[line_sid]:
                return "stale", last["id"]
        return "ok", last["id"]

    def states(self) -> dict[str, LineState]:
        """每条线的情况（同一批里每个源文件只读一次）。"""
        files: dict[str, list[bytes] | None] = {}
        return {sid: self.line_state(sid, files) for sid in self._lines}

    def marks(self) -> dict[str, Literal["none", "stale", "ok"]]:
        """每条线的情况，不带没走到的结局个数（不用把每次运行叠到图上：列功能线时用，快）。"""
        files: dict[str, list[bytes] | None] = {}
        return {sid: self._walked(sid, files)[0] for sid in self._lines}

    def basis_text(self) -> str:
        """合起来用了哪些运行：「全量 #22（12-08 14:03）+ 之后 7 次部分运行」、「还没跑过全量，只看了 3 次部分运行」；
        命令行的部分运行到了上限时末尾加「（更早的部分运行已清理）」。"""
        n = len(self.partials)
        if self.base is None:
            text = f"还没跑过全量，只看了 {n} 次部分运行"
        else:
            text = f"全量 #{self.base['id']}（{_local_time(self.base.get('finished_at') or '')}）"
            if n:
                text += f"+ 之后 {n} 次部分运行"
        return text + ("（更早的部分运行已清理）" if self.older_pruned else "")

    def tests_on_line(self, line_sid: str) -> list[str]:
        """走过这条线的测试（按字母排序）：每个测试取最新那次运行里的记录，执行过这条线入口函数的。"""
        entries = line_entries(self._graph, self._line(line_sid))
        latest: dict[str, frozenset[str]] = {}
        for f in self._facts:
            for test, keys in f.tests.items():
                latest.setdefault(test, keys)
        return sorted(test for test, keys in latest.items() if keys & entries)

    def lines_walked_by(self, run_id: int) -> list[str]:
        """这次运行走过的线（按图里的顺序；同 _walked 的标准：入口函数被名字非空的测试执行过）。不在合起来看的运行里
        （没有路径、没有函数索引）时空表。"""
        f = next((f for f in self._facts if f.run["id"] == run_id), None)
        if f is None:
            return []
        return [sid for sid, ln in self._lines.items() if line_entries(self._graph, ln) & f.keys]

    def split_for_run(self, run_id: int, line_sid: str | None) -> tuple[list[Outcome], int]:
        """一次运行自己算出的没走到的结局里：(合起来也没走到的——合起来的那一条, 合起来有别的运行走到了的个数)。"""
        if line_sid is not None:
            self._line(line_sid)
        found = self._uncovered(run_id)
        if found is None:
            return [], 0
        rows: list[Outcome] = []
        elsewhere = 0
        for o in found.outcomes(line_sid):
            merged = self._merged()[0].get((o.function, o.node))
            if merged is None:
                elsewhere += 1
            else:
                rows.append(merged)
        return rows, elsewhere


_cache: OrderedDict[tuple, MergedView] = OrderedDict()
_cache_lock = threading.Lock()


def stored_uncovered(store: Store, project_id: str, analysis_id: int, graph: ProjectGraph
                     ) -> Callable[[int], Uncovered | None]:
    """直接从库里算一次运行叠到这张图上的没走到的结局（shared.uncovered_of）；读不出来时 None（当那次运行不在）。没有
    自己的缓存的调用方（挑一条线的测试、命令行的汇总）给 merged_view 用。"""
    def uncovered(run_id: int) -> Uncovered | None:
        try:
            return uncovered_of(store, project_id, run_id, analysis_id, graph)
        except (OSError, EOFError, ValueError):
            return None

    return uncovered


def merged_view(store: Store, project_id: str, analysis_id: int, graph: ProjectGraph, root: Path,
                uncovered: Callable[[int], Uncovered | None]) -> MergedView | None:
    """这个项目此刻合起来看的测试情况；一次有路径的运行都没有时 None。graph 是 analysis_id 那次分析的图，root 是项目
    目录（算线的指纹用），uncovered(run_id) 给出一次运行叠到这张图上的没走到的结局（调用者自己缓存）。合好的结果按
    (库、项目、分析、运行) 留最近几份；线的指纹每次按现在的源码算。"""
    base = store.latest_full_run(project_id)
    partials = store.runs_with_paths_after(project_id, None if base is None else base["id"])
    if base is None and not partials:
        return None
    key = (str(store.path), project_id, analysis_id, str(root), None if base is None else base["id"],
           tuple(r["id"] for r in partials))
    with _cache_lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
            return hit
    facts = [f for f in (_facts_of(store, project_id, graph, r) for r in ([base] if base else []) + partials)
             if f is not None]
    view = MergedView(graph, root, base, partials, facts, uncovered)
    with _cache_lock:
        _cache[key] = view
        while len(_cache) > _CACHE_SIZE:
            _cache.popitem(last=False)
    return view


def _facts_of(store: Store, project_id: str, graph: ProjectGraph, run: dict) -> _Facts | None:
    """一次运行执行过的函数放到图上；没有函数索引（较早的代码存的）、路径被清理了时 None。"""
    index = store.run_function_index(project_id, run["id"])
    meta = None if index is None else store.run_paths_meta(project_id, run["id"])
    if index is None or meta is None:
        return None
    placed = place_run_functions(graph, run_paths_from_json({**meta, "tests": []}), index["functions"])
    tests: dict[str, frozenset[str]] = {}
    for test, used in index["tests"].items():
        if test:  # 测试之外的执行（收集时导入模块等）不算
            tests[test] = frozenset(k for k in (placed[i] for i in used) if k is not None)
    keys = frozenset().union(*tests.values()) if tests else frozenset()
    sids = frozenset(graph.functions[k].sid or k for k in keys)
    return _Facts(run, keys, sids, tests)


def _local_time(text: str) -> str:
    """ISO 时间 → 本地时间 MM-DD HH:MM；读不了时原样。"""
    try:
        return datetime.fromisoformat(text).astimezone().strftime("%m-%d %H:%M")
    except ValueError:
        return text
