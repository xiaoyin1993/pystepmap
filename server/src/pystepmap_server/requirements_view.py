"""需求列表给界面的形状：项目里的需求（现读文件）、各自和最新一次分析的图的对照、设计的每个结局有没有测试走到，
以及把设计的流程画出来用的图。只读项目文件。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from pystepmap import requirements as rq
from pystepmap.model import ProjectGraph, to_json
from pystepmap.runpath import Outcome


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


def requirements_view(root: Path, graph: ProjectGraph, missed: Missed | None, basis: str | None) -> dict:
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
    功能线时 line_sid 为 None），否则 None。"""
    found = rq.load_requirements(root)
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
                "design_line": key if key in design.functions else None, "comparison": None, "reachable_status": r.status}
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
        out.append(item)
    items = {id(r): item for r, item in zip(found, out, strict=True)}
    for r, item in zip(found, out, strict=True):  # 整条变化：最后一步那一版和现在的代码对照的结果是"现在的代码"
        item["history"] = [step(r, s) for s in r.history]
        item["now"] = None
        last = r.history[-1] if r.history else None
        if last is not None and last.kind != "deleted" and last.req is not None:
            cmp = items[id(last.req)]["comparison"] if id(last.req) in items else None
            if cmp is not None:
                item["now"] = {"title": cmp["line_title"] or last.title, "line_sid": cmp["line_sid"] or None}
    return {"requirements": out, "graph": json.loads(to_json(design)), "basis": basis if missed is not None else None}
