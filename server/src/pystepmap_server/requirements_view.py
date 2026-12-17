"""需求列表给界面的形状：项目里的需求（现读文件）、各自和最新一次分析的图的对照、设计的每个结局有没有测试走到，
以及把设计的流程画出来用的图。只读项目文件。

换引擎弄得对不上的需求（平台的需求页、MCP 的 get_requirement / list_requirements、命令行 pystepmap requirements 共用）：
升级了 pystepmap 之后，引擎认出的调用、节点的标题可能变了，需求的设计因此对不上，代码却没改。engine_switch 找最近一次
换引擎（引擎不是现在这个的最后一次分析，和它之后的第一次——清理旧分析时这两次一直留着），SwitchBreaks 看哪些现在对不上
的需求在换之前那次对得上、换之后第一次就对不上：这些标出来，说可能是引擎引起的。换之后第一次还对得上、后来才对不上的
不标（是后来改代码弄的）。"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from pystepmap import requirements as rq
from pystepmap.model import ProjectGraph, from_json, to_json
from pystepmap.runpath import Outcome

from .store import DB_NAME, Store, default_home


@dataclass(frozen=True)
class EngineSwitch:
    """最近一次换引擎：before 是引擎不是现在这个的最后一次分析，after 是它之后的第一次（用的就是现在的引擎；命令行用
    现在的引擎现分析、平台还没用它分析过时 None）。分析信息是 Store.list_analyses 的形状；engine 是现在的引擎。"""

    before: dict
    after: dict | None
    engine: str

    def text(self) -> str:
        """一句说明（需求页、get_requirement、命令行逐字一样）"""
        b = self.before["id"]
        when = (f"平台上最近一次分析（#{b}）时还对得上，用现在的引擎分析就对不上了" if self.after is None else
                f"换之前的最后一次分析（#{b}）时还对得上，换之后的第一次分析（#{self.after['id']}）就对不上了")
        return (f"引擎换过（{self.before['engine_version']} → {self.engine}）：{when}。差异可能是新引擎认出的调用、节点的标题变了"
                "引起的，不一定是代码改了；差异在没改过的代码上的，按现在的图重画设计。")

    def as_json(self) -> dict:
        return {"before": self.before["id"], "after": None if self.after is None else self.after["id"],
                "from": self.before["engine_version"], "to": self.engine, "text": self.text()}


def engine_switch(analyses: list[dict], engine: str) -> EngineSwitch | None:
    """analyses：项目的分析，新的在前（Store.list_analyses）；engine：现在的引擎（平台上是最新一次分析用的，命令行是
    它自己的）。都是这个引擎（没换过，或者换之前的分析已经清理掉了）时 None。"""
    for i, a in enumerate(analyses):
        if a["engine_version"] != engine:
            return EngineSwitch(a, analyses[i - 1] if i else None, engine)
    return None


class SwitchBreaks:
    """看哪些需求是换引擎弄得对不上的。图用 graph（分析 id → 图，取不到时 None）按需载入，一次调用里每张最多载入一次；
    结果按（两次分析、需求的文件、编号、功能线、流程原文、是不是删除块）记下，同样的问题不再载入图。线程安全。"""

    def __init__(self, graph: Callable[[int], ProjectGraph | None], size: int = 2000):
        self._graph = graph
        self._size = size
        self._seen: dict[tuple, bool] = {}
        self._lock = threading.Lock()

    def which(self, sw: EngineSwitch, reqs: Iterable[rq.Requirement], now_id: int | None) -> set[int]:
        """reqs 里换引擎弄得对不上的，id(需求) 的集合。reqs 要是读得懂、后来没被别的变更改过、现在对不上的；now_id 是
        "现在"用的那次分析（就是 after 时不用再比；命令行现分析的为 None）。换之前、之后那次的图已经不在了时不算。"""
        after = None if sw.after is None or sw.after["id"] == now_id else sw.after["id"]
        loaded: dict[int, ProjectGraph | None] = {}

        def matches(aid: int, r: rq.Requirement) -> bool | None:
            if aid not in loaded:
                loaded[aid] = self._graph(aid)
            g = loaded[aid]
            return None if g is None else rq.compare(r, g).matches

        out: set[int] = set()
        for r in reqs:
            key = (sw.before["id"], after, r.file, r.id, r.line, r.flow_text, r.deletes)
            with self._lock:
                hit = self._seen.get(key)
            if hit is None:
                hit = bool(matches(sw.before["id"], r)) and (after is None or matches(after, r) is False)
                with self._lock:
                    if len(self._seen) >= self._size:
                        self._seen.clear()
                    self._seen[key] = hit
            if hit:
                out.add(id(r))
        return out


def stored_graph(store: Store) -> Callable[[int], ProjectGraph | None]:
    """SwitchBreaks 用的：从库里取一次分析的图（不经过别的缓存，不把最新一次的图挤出去）"""
    def load(analysis_id: int) -> ProjectGraph | None:
        text = store.graph_json(analysis_id)
        return None if text is None else from_json(text)
    return load


def platform_switch(root: Path, engine: str) -> tuple[EngineSwitch, SwitchBreaks] | None:
    """命令行 pystepmap requirements 用（它自己不记历史）：本机平台上有这个项目（数据目录里有库、有根目录就是 root 的
    项目）、它的分析里换过引擎时，(最近一次换引擎, 看需求用的 SwitchBreaks)；平台没用过（不为它建库）、没有这个项目、
    没换过时 None。"""
    db = default_home() / DB_NAME
    if not db.exists():
        return None
    store = Store(db)
    target = root.resolve()
    project = next((p for p in store.list_projects() if Path(p["root"]).resolve() == target), None)
    sw = None if project is None else engine_switch(store.list_analyses(project["id"]), engine)
    return None if sw is None else (sw, SwitchBreaks(stored_graph(store)))


class Missed(Protocol):
    """没走到的结局：outcomes(功能线 sid) 给这条线上的（shared.Uncovered、merged.MergedView 都是）；不是图里的线抛
    LookupError。"""

    def outcomes(self, line_sid: str | None = None) -> list[Outcome]: ...


def _coverage(cmp: rq.Comparison, missed: Missed | None) -> list[dict]:
    """设计的每个结局：covered（有测试走到）/ uncovered / uncertain（运行之后代码改过，对不上）/ added（那次运行时还没有这个结局）/ missing（实现里还
    没有）/ unknown（没有跑完的测试运行，或者功能线对不上）。"""
    state: dict[str, str] = {}
    known = False
    if missed is not None and cmp.line_sid:
        try:
            state = {o.node: ("added" if o.added else "uncertain" if o.uncertain else "uncovered")
                     for o in missed.outcomes(cmp.line_sid)}
            known = True
        except LookupError:
            pass
    return [{"title": title, "kind": kind, "node": sid,
             "covered": "missing" if not sid else state.get(sid, "covered") if known else "unknown"}
            for title, kind, sid in cmp.outcomes]


def requirements_view(root: Path, graph: ProjectGraph, missed: Missed | None, basis: str | None,
                      switch: tuple[EngineSwitch, SwitchBreaks] | None = None, now_id: int | None = None) -> dict:
    """{"requirements": [...], "graph": 设计流程的图（和分析结果同一个格式；读不懂的需求不在里面）, "basis": 算测试覆盖
    用的是哪些运行（合起来看的说明，如"全量 #22（12-08 14:03）+ 之后 7 次部分运行"）或 None}。每条需求：id、title、status、line、description、flow、file、text（文件原文；读不了的文件为空）、errors、
    archived（OpenSpec 已归档的变更里的：当时的设计）、deletes（删除块：没有设计图，对照反过来）、design_line（它在
    graph 里的功能线 id，读不懂、删除块时 None）、comparison（读不懂、有 later 时 None）、reachable_status、later、
    unordered、also_changing。comparison：line_sid、line_title、matches、differences（kind、text、type、title、node——实现里的
    节点 sid、design_nodes——设计图里对应的节点 sid，retitled 连同并进它的结局）、notes、outcomes。later（已归档、后来的变更又动过这条线；没有时
    None）：next / latest（change、label、kind changed|deleted、id——那一版需求的编号，只有"（删除）"小节时是那个变更的第一条
    需求，都没有时 None、file、to——renamed 的新名字、evidence——从正文认出来的原句）、text、differences（同上的形状，
    later_removed / later_kind 带这一版设计图上的节点）、notes。history（已归档、specs/ 的这条线从第一版到最后的整条变化，
    少于两步时 []）：change、label、kind first|changed|renamed|deleted、title、id、file、differences（kind、text：和前一步比）、
    evidence、current（就是这一版）。now：history 最后一步不是删掉、那一版和现在的代码对照过时 {title, line_sid}（没对上
    功能线时 line_sid 为 None），否则 None。engine_switch：换引擎弄得对不上的（switch 是最近一次换引擎和看需求用的
    SwitchBreaks，now_id 是 graph 那次分析）时 EngineSwitch.as_json()——before、after（两次分析的 id）、from、to（引擎）、
    text，否则 None。"""
    found = rq.load_requirements(root)
    mismatched: list[rq.Requirement] = []
    design = rq.design_graph(found)
    first_of = {}  # 变更 → 它的第一条需求的编号（只有"（删除）"小节的那一版跳到这里）
    for r in found:
        first_of.setdefault(rq.change_of(r), r.id)

    def version(ver: rq.Version | None) -> dict | None:
        if ver is None:
            return None
        return {"change": ver.change, "label": rq.change_label(ver.change), "kind": ver.kind,
                "id": ver.req.id if ver.req is not None else first_of.get(ver.change), "file": ver.file,
                "to": ver.to, "evidence": ver.evidence}

    def step(r: rq.Requirement, s: rq.HistoryStep) -> dict:
        return {"change": s.change, "label": rq.change_label(s.change), "kind": s.kind, "title": s.title,
                "id": s.req.id if s.req is not None else first_of.get(s.change), "file": s.file,
                "differences": [{"kind": d.kind, "text": d.text} for d in s.differences], "evidence": s.evidence,
                "current": s.req is r}

    out = []
    for r in found:
        key = f"{r.file}::{r.id}"
        item = {"id": r.id, "title": r.title, "status": r.status, "line": r.line, "description": r.description,
                "flow": r.flow_text, "file": r.file, "text": r.text, "errors": r.errors, "archived": r.archived,
                "deletes": r.deletes, "unordered": r.unordered, "also_changing": r.also_changing, "later": None,
                "design_line": key if key in design.functions else None, "comparison": None, "reachable_status": r.status,
                "engine_switch": None}
        sids: dict[tuple[str, str], list[str]] = {}
        for it in rq._all_items(r.items):
            sids.setdefault((it.kind, rq._norm(it.title)), []).append(f"{it.kind}:L{it.line}")
        if r.later is not None:  # 后来的变更又动过这条线：不和现在的代码比
            item["later"] = {
                "next": version(r.later.next), "latest": version(r.later.latest), "text": rq.later_text(r),
                "notes": r.later.notes,
                "differences": [{"kind": d.kind, "text": d.text, "type": d.type, "title": d.title, "node": "",
                                 "design_nodes": sids.get((d.type, rq._norm(d.title)), []) if d.kind != "later_added" else []}
                                for d in r.later.differences]}
        elif not r.errors:
            cmp = rq.compare(r, graph)
            outcomes = _coverage(cmp, missed)
            covered = None if any(o["covered"] == "unknown" for o in outcomes) or not outcomes else \
                all(o["covered"] == "covered" for o in outcomes)
            item["comparison"] = {
                "line_sid": cmp.line_sid, "line_title": cmp.line_title, "matches": cmp.matches, "notes": cmp.notes,
                "differences": [{"kind": d.kind, "text": d.text, "type": d.type, "title": d.title, "node": d.node,
                                 "design_nodes": [sid for kind, title in [(d.type, d.title), *d.folded]
                                                  for sid in sids.get((kind, rq._norm(title)), [])] if d.kind != "extra" else []}
                                for d in cmp.differences],
                "outcomes": outcomes}
            item["reachable_status"] = rq.reachable_status(r, cmp, covered)
            if not cmp.matches:
                mismatched.append(r)
        out.append(item)
    items = {id(r): item for r, item in zip(found, out, strict=True)}
    if switch is not None and mismatched:
        sw, breaks = switch
        for rid in breaks.which(sw, mismatched, now_id):
            items[rid]["engine_switch"] = sw.as_json()
    for r, item in zip(found, out, strict=True):  # 整条变化：最后一步那一版和现在的代码对照的结果是"现在的代码"
        item["history"] = [step(r, s) for s in r.history]
        item["now"] = None
        last = r.history[-1] if r.history else None
        if last is not None and last.kind != "deleted" and last.req is not None:
            cmp = items[id(last.req)]["comparison"] if id(last.req) in items else None
            if cmp is not None:
                item["now"] = {"title": cmp["line_title"] or last.title, "line_sid": cmp["line_sid"] or None}
    return {"requirements": out, "graph": json.loads(to_json(design)), "basis": basis if missed is not None else None}
