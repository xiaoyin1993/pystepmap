"""需求模块：需求文件、设计流程的文本、和实现的对照。"""

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from pystepmap import requirements as rq
from pystepmap.analyze import analyze_project
from pystepmap.cli import main

TRANSFER = Path(__file__).resolve().parents[2] / "examples" / "transfer"


@pytest.fixture(scope="module")
def graph():
    return analyze_project(TRANSFER)


@pytest.fixture(scope="module")
def shipped():
    [r] = rq.load_requirements(TRANSFER)
    return r


def variant(shipped, old: str, new: str, **kw) -> rq.Requirement:
    assert old in shipped.flow_text
    r = rq.parse_requirement(rq.render_requirement(rq.Requirement(
        "R009", "改过的", kw.get("status", "已确认"), kw.get("line", "账户转账"), "", shipped.flow_text.replace(old, new))))
    assert r.errors == []
    return r


def kinds(cmp: rq.Comparison) -> list[tuple[str, str]]:
    return [(d.kind, d.title) for d in cmp.differences]


def test_the_example_requirement_matches_the_example_code(shipped, graph):
    assert (shipped.id, shipped.title, shipped.status, shipped.line, shipped.errors) == ("R001", "账户转账", "已确认", "账户转账", [])
    assert shipped.file == ".pystepmap/requirements/R001-账户转账.md" and "重复提交" in shipped.description
    cmp = rq.compare(shipped, graph)
    assert cmp.matches and cmp.differences == [] and cmp.notes == []
    assert cmp.line_sid == "line:transfer_workflow.py::TransferWorkflow.run"
    assert [(t, k) for t, k, sid in cmp.outcomes if sid] == [
        ("重复请求，不再处理", "skipped"), ("参数不合法，已拒绝", "failed"), ("超过单笔限额，已拒绝", "failed"),
        ("余额不足，已拒绝", "failed"), ("已转人工复核", "skipped"), ("转账失败，资金已解冻", "failed"), ("转账完成", "ok")]
    assert rq.reachable_status(shipped, cmp) == "已实现" and rq.reachable_status(shipped, cmp, covered=True) == "已完成"


def test_each_kind_of_difference_is_reported(shipped, graph):
    more = rq.compare(variant(shipped, "步骤：查询可用余额\n", "步骤：查询可用余额\n步骤：风控打分\n"), graph)
    assert kinds(more) == [("missing", "风控打分")] and not more.matches
    assert rq.reachable_status(variant(shipped, "步骤：冻结资金\n", ""), more) == "已确认"
    fewer = rq.compare(variant(shipped, "步骤：冻结资金\n", ""), graph)
    assert kinds(fewer) == [("extra", "冻结资金")] and fewer.differences[0].node.startswith("step:")
    wrong = rq.compare(variant(shipped, "结局（跳过）：已转人工复核", "结局（失败）：已转人工复核"), graph)
    assert kinds(wrong) == [("kind", "已转人工复核")] and "设计的是失败，实现的是跳过" in wrong.differences[0].text
    swapped = rq.compare(variant(shipped, "步骤：冻结资金\n步骤：执行转账", "步骤：执行转账\n步骤：冻结资金"), graph)
    assert {k for k, _ in kinds(swapped)} == {"order"} and "执行转账 → 冻结资金" in swapped.differences[0].text
    # 路上有一个没实现的步骤时，调换顺序照样报得出来
    both = rq.compare(variant(shipped, "步骤：冻结资金\n步骤：执行转账", "步骤：风控打分\n步骤：执行转账\n步骤：冻结资金"), graph)
    assert {k for k, _ in kinds(both)} == {"missing", "order"}
    # 判断走错了分支：设计说"是"之后执行转账，实现里"是"是去人工复核
    branch = rq.compare(variant(
        shipped, "判断：需要人工复核？\n  是：\n    步骤：提交人工复核\n    结局（跳过）：已转人工复核",
        "判断：需要人工复核？\n  否：\n    步骤：提交人工复核\n    结局（跳过）：已转人工复核"), graph)
    assert "order" in {k for k, _ in kinds(branch)}
    assert any("需要人工复核？（否） → 提交人工复核" in d.text for d in branch.differences)


def test_one_misplaced_node_is_reported_once_not_once_per_path(shipped, graph):
    """一个判断放错了位置会让好几条路都走不通：只报这一个节点"位置和设计不一样"，说清设计里它前后是谁、实现里在
    第几行，附一条走不通的路当例子。"""
    moved = rq.compare(variant(
        shipped,
        "判断：需要人工复核？\n  是：\n    步骤：提交人工复核\n    结局（跳过）：已转人工复核\n步骤：冻结资金\n",
        "步骤：冻结资金\n判断：需要人工复核？\n  是：\n    步骤：提交人工复核\n    结局（跳过）：已转人工复核\n"), graph)
    [d] = moved.differences
    assert (d.kind, d.type, d.title) == ("order", "step", "冻结资金") and d.node.startswith("step:")
    assert "步骤「冻结资金」的位置和设计不一样" in d.text
    assert "设计里它在「余额不足？」之后、「需要人工复核？」之前" in d.text and "实现里它在第 " in d.text
    assert "因此设计的 3 条路按顺序走不通，例如：" in d.text


def test_line_not_found_means_nothing_is_implemented(shipped, graph):
    for name in ("还没有的流程", ""):
        cmp = rq.compare(variant(shipped, "步骤：冻结资金\n", "步骤：冻结资金\n", line=name), graph)
        assert not cmp.matches and cmp.line_sid == "" and cmp.differences[0].kind == "no_line"
        assert sum(1 for d in cmp.differences if d.kind == "missing") == len(rq._all_items(shipped.items))
    assert rq.find_line(graph, "line:transfer_workflow.py::TransferWorkflow.run").title == "账户转账"
    assert rq.find_line(graph, "TransferWorkflow.run").title == "账户转账"


def test_flow_text_problems_are_reported_with_line_numbers():
    def errors(text: str) -> list[str]:
        return rq.parse_flow(text)[1]

    assert errors("") == ["流程是空的"]
    assert "第 1 行：读不懂" in errors("先做点什么")[0]
    assert errors("步骤：a\n\t步骤：b") == ["第 2 行：缩进要用空格，不要用制表符"]
    assert errors("步骤：a\n  步骤：b") == ["第 2 行：缩进多了（上一行不是判断的分支、也不是循环）"]
    assert errors("结局（好）：x") == ["第 1 行：结局要写成 结局（成功）： / 结局（跳过）： / 结局（失败）："]
    assert errors("结局（成功）：x\n步骤：y") == ["第 2 行：前面已经是结局，这一行走不到"]
    assert errors("判断：c？\n  步骤：x") == ["第 2 行：判断的下面只能是 是： 或 否：，然后再缩进一层写内容"]
    assert errors("是：\n  步骤：x")[0] == "第 1 行：是： 只能写在判断的下面"
    assert errors("步骤：") == ["第 1 行：步骤 没有写标题"]
    assert errors("步骤：a\n  失败时：") == ["第 2 行：失败时： 下面没有内容"]
    items, errs = rq.parse_flow("判断: c?\n  是:\n    结局(失败): 不行\n  否:\n    步骤: 继续\n循环：每一项\n  步骤：处理\n结局（成功）：好")
    assert errs == [] and [i.kind for i in items] == ["cond", "loop", "end"]
    assert items[0].yes[0].end_kind == "failed" and items[0].no[0].title == "继续" and items[1].body[0].title == "处理"
    paths, cut = rq.design_paths(items)
    assert not cut and len(paths) == 3  # 是 → 不行；否 → 进循环体；否 → 不进循环体


def test_requirement_file_problems_are_listed_not_raised(tmp_path):
    folder = tmp_path / rq.DIR
    folder.mkdir(parents=True)
    (folder / "a.md").write_text("没有标题\n- 编号：X1\n- 状态：进行中\n", encoding="utf-8")
    (folder / "b.md").write_text("# 好的\n- 编号：R002\n- 状态：草稿\n- 功能线：x\n## 设计的流程\n```flow\n步骤：a\n```\n", encoding="utf-8")
    (folder / "c.md").write_text("# 重号\n- 编号：R002\n- 状态：草稿\n## 设计的流程\n```flow\n步骤：a\n```\n", encoding="utf-8")
    (folder / "d.md").write_bytes(b"\xff\xfe")
    (folder / "link.md").symlink_to(folder / "b.md")
    got = {Path(r.file).name: r for r in rq.load_requirements(tmp_path)}
    assert sorted(got) == ["a.md", "b.md", "c.md", "d.md"]
    assert len(got["a.md"].errors) == 4 and got["b.md"].errors == [] and got["b.md"].items[0].title == "a"
    assert got["c.md"].errors == ["编号 R002 和 .pystepmap/requirements/b.md 重复"] and "读不了" in got["d.md"].errors[0]
    assert rq.load_requirements(tmp_path / "nope") == []


def test_save_creates_numbers_and_rewrites_and_refuses_bad_input(tmp_path):
    flow = "步骤：a\n结局（成功）：好"
    first = rq.save_requirement(tmp_path, title="大额  转账/复核", line="账户转账", description="说明", flow=flow)
    assert (first.id, first.status, first.file) == ("R001", "草稿", ".pystepmap/requirements/R001-大额-转账-复核.md")
    second = rq.save_requirement(tmp_path, title="第二条", line="", description="", flow=flow)
    assert second.id == "R002"
    again = rq.save_requirement(tmp_path, id="R001", title="改了标题", line="账户转账", description="新说明", flow=flow, status="已确认")
    assert again.file == first.file  # 整条改写，文件名不变
    loaded = {r.id: r for r in rq.load_requirements(tmp_path)}
    assert (loaded["R001"].title, loaded["R001"].status, loaded["R001"].description, loaded["R001"].errors) == ("改了标题", "已确认", "新说明", [])
    before = sorted(p.name for p in (tmp_path / rq.DIR).iterdir())
    for kw, match in (({"title": " "}, "没有标题"), ({"status": "完成了"}, "状态要是"), ({"flow": "乱写"}, "读不懂"),
                      ({"id": "R077"}, "没有编号是 R077"), ({"description": "```py"}, "不要写")):
        args = {"title": "t", "line": "", "description": "", "flow": flow, **kw}
        with pytest.raises(rq.RequirementError, match=match):
            rq.save_requirement(tmp_path, **args)
    assert sorted(p.name for p in (tmp_path / rq.DIR).iterdir()) == before


def test_cli_lists_requirements_with_the_comparison(tmp_path, capsys):
    assert main(["requirements", str(TRANSFER)]) == 0
    out = capsys.readouterr().out
    assert "R001  账户转账  [已确认]" in out and "设计和实现对得上（功能线：账户转账）" in out
    work = tmp_path / "transfer"
    shutil.copytree(TRANSFER, work, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    f = work / rq.DIR / "R001-账户转账.md"
    f.write_text(f.read_text(encoding="utf-8").replace("步骤：冻结资金\n", "步骤：冻结资金\n步骤：风控打分\n"), encoding="utf-8")
    assert main(["requirements", str(work)]) == 1
    assert "和实现有 1 处不一致（功能线：账户转账）" in capsys.readouterr().out
    text = f.read_text(encoding="utf-8")
    f.write_text(text.replace("账户转账", "退款"), encoding="utf-8")  # 功能线还没有实现：不数成几处不一致
    assert main(["requirements", str(work)]) == 1
    out = capsys.readouterr().out
    assert "  图上找不到功能线「退款」（还没有实现，或者名字对不上、对上不止一条）；设计的 " in out and "处不一致" not in out
    f.write_text("乱写", encoding="utf-8")
    assert main(["requirements", str(work)]) == 2
    assert main(["requirements", str(tmp_path)]) == 0 and "里没有需求" in capsys.readouterr().out


def test_design_graph_has_the_same_shape_as_an_analysed_graph(shipped):
    """设计的流程变成的图：节点、连线的类型和代码的图一样（平台的画布直接画），能写成 JSON 再读回来。"""
    from pystepmap.model import from_json, to_json

    bad = rq.parse_requirement("# 坏的\n- 编号：R002\n- 状态：草稿\n## 设计的流程\n```flow\n乱写\n```\n", "x.md")
    g = rq.design_graph([shipped, bad])
    assert list(g.functions) == [".pystepmap/requirements/R001-账户转账.md::R001"] and len(g.lines) == 1
    line = g.lines[0]
    assert (line.title, line.group, line.sid) == ("账户转账", "需求", "line:.pystepmap/requirements/R001-账户转账.md::R001")
    fg = g.functions[line.id]
    assert [n.type for n in fg.nodes[:4]] == ["start", "step", "cond", "end"] and fg.nodes[1].sid == "step:L1"
    assert sorted({e.kind for e in fg.edges}) == ["next", "no", "raise", "yes"]
    [fail] = [e for e in fg.edges if e.kind == "raise"]
    by_id = {n.id: n for n in fg.nodes}
    assert (by_id[fail.src].title, by_id[fail.dst].title) == ("执行转账", "解冻资金")
    assert [(n.title, n.end_kind) for n in fg.nodes if n.type == "end"][-1] == ("转账完成", "ok")
    assert not [e for e in fg.edges if by_id[e.src].type == "end"]  # 结局没有出边
    assert to_json(from_json(to_json(g))) == to_json(g)
    loop = rq.design_graph([rq.parse_requirement(
        "# 循环\n- 编号：R003\n- 状态：草稿\n## 设计的流程\n```flow\n循环：每一项\n  步骤：处理\n步骤：收尾\n```\n", "y.md")])
    fg = next(iter(loop.functions.values()))
    assert [(e.kind) for e in fg.edges] == ["next", "loop_each", "loop_back", "loop_exit", "next"]
    assert (fg.nodes[-1].title, fg.nodes[-1].sid) == (rq.NO_END_TITLE, "end:implicit")


# ---------- 需求写在 OpenSpec 的文件里 ----------

def openspec_project(tmp_path, shipped, design: str) -> Path:
    root = tmp_path / "transfer"
    shutil.copytree(TRANSFER, root)
    change = root / "openspec" / "changes" / "add-review"
    change.mkdir(parents=True)
    (change / "design.md").write_text(design.replace("FLOW", shipped.flow_text), encoding="utf-8")
    return root


def test_flow_blocks_in_openspec_files_are_requirements(tmp_path, shipped, graph):
    """进行中的变更、当前规格、归档的变更里的 flow 代码块各是一条需求（归档的排在最后，状态"已归档"）；别的代码块不读。"""
    root = openspec_project(tmp_path, shipped, """# Design

## 流程变化

~~~python
# 不是标题
```flow 也不是流程
~~~

```flow
功能线：账户转账
FLOW
```

## 另一条线

```flow
功能线: 还没有的功能线
步骤：没写完
```
""")
    block = f"```flow\n功能线：账户转账\n{shipped.flow_text}\n```\n"
    for rel in ("openspec/changes/archive/2026-01-01-old/design.md", "openspec/specs/transfer/spec.md"):
        (root / rel).parent.mkdir(parents=True)
        (root / rel).write_text("# 转账\n\n" + block, encoding="utf-8")
    found = rq.load_requirements(root)
    assert [(r.id, r.source, r.status, r.line) for r in found] == [
        ("R001", "pystepmap", "已确认", "账户转账"),
        ("add-review", "openspec", "已确认", "账户转账"),
        ("add-review#2", "openspec", "已确认", "还没有的功能线"),
        ("specs/transfer", "openspec", "已实现", "账户转账"),
        ("archive/2026-01-01-old", "openspec", "已归档", "账户转账")]
    change, other, spec, old = found[1:]
    assert old.archived and old.title == "2026-01-01-old：转账" and not any(r.archived for r in found[:-1])
    assert (change.title, change.file, change.errors) == ("add-review：流程变化", "openspec/changes/add-review/design.md", [])
    assert change.flow_text == shipped.flow_text and rq.compare(change, graph).matches and rq.compare(spec, graph).matches
    assert spec.title == "specs/transfer：转账" and other.title == "add-review：另一条线"
    assert [d.kind for d in rq.compare(other, graph).differences] == ["no_line", "missing"]
    assert len({f"{r.file}::{r.id}" for r in found}) == 5  # 界面拿它当键


def test_an_openspec_flow_block_must_name_its_line_and_is_never_written(tmp_path, shipped):
    root = openspec_project(tmp_path, shipped, "```flow\nFLOW\n```\n")
    [_, r] = rq.load_requirements(root)
    assert (r.id, r.title) == ("add-review", "add-review") and "功能线" in r.errors[0]
    before = (root / r.file).read_text(encoding="utf-8")
    with pytest.raises(rq.RequirementError, match="OpenSpec"):
        rq.save_requirement(root, title="改", line="账户转账", description="", flow="步骤：参数校验", id="add-review")
    saved = rq.save_requirement(root, title="新的", line="账户转账", description="", flow="步骤：参数校验")
    assert saved.id == "R002" and (root / r.file).read_text(encoding="utf-8") == before
    assert rq.uses_openspec(root) and not rq.uses_openspec(TRANSFER) and rq.load_openspec(TRANSFER) == []


def test_when_nothing_pairs_the_comparison_says_titles_are_the_likely_cause(shipped, graph):
    r = rq.parse_requirement(rq.render_requirement(rq.Requirement(
        "R009", "措辞不一样", "已确认", "账户转账", "", "步骤：检查参数\n结局（成功）：转完了")))
    cmp = rq.compare(r, graph)
    assert {d.title for d in cmp.differences if d.kind == "missing"} == {"检查参数", "转完了"}
    assert "一个都没配上" in cmp.notes[0] and "get_flow" in cmp.notes[0]
    assert not any("一个都没配上" in n for n in rq.compare(variant(shipped, "步骤：参数校验", "步骤：检查参数"), graph).notes)


REFUND = '''\
from pystepkit import condition, outcome, step, workflow


@step(title="查询订单")
def load_order(order_id): ...


@step(title="提交人工审核")
def submit_review(order): ...


@step(title="原路退款")
def do_refund(order): ...


@condition(title="金额超过自动退款上限？")
def over_limit(order): ...


@condition(title="退款成功？")
def refund_ok(result): ...


@workflow(title="订单退款")
def refund(order_id):
    order = load_order(order_id)
    if over_limit(order):
        submit_review(order)
        return outcome("skipped", title="已转人工审核")
    result = do_refund(order)
    if refund_ok(result):
        return outcome("ok", title="退款完成")
    return outcome("failed", title="退款失败")
'''
REFUND_FLOW = """\
步骤：查询订单
判断：金额超过自动退款上限？
  是：
    步骤：提交人工审核
    结局（跳过）：已转人工审核
步骤：原路退款
判断：退款成功？
  否：
    结局（失败）：退款失败
结局（成功）：退款完成
"""


def test_a_missing_condition_does_not_blame_the_condition_above_it(tmp_path):
    """设计里在一个判断的分支下新加一个还没实现的判断：只报这个新判断没有实现，经过它的路不比走向——实现里没有它，
    它的两个分支分不开，硬比会把走不通算到它上面那个位置没错的判断头上。"""
    (tmp_path / "refund.py").write_text(REFUND, encoding="utf-8")
    graph = analyze_project(tmp_path)

    def cmp_of(flow: str) -> rq.Comparison:
        r = rq.parse_requirement(rq.render_requirement(rq.Requirement("R001", "退款", "已确认", "订单退款", "", flow)))
        assert r.errors == []
        return rq.compare(r, graph)

    same = cmp_of(REFUND_FLOW)
    assert same.matches and same.notes == []
    old = "    步骤：提交人工审核\n    结局（跳过）：已转人工审核\n"
    for new in ("    判断：VIP 用户？\n      否：\n        步骤：提交人工审核\n        结局（跳过）：已转人工审核\n",  # VIP 落回主线
                "    判断：VIP 用户？\n      否：\n        结局（失败）：金额过大，已拒绝\n"):  # 两个分支都和实现不一样
        vip = cmp_of(REFUND_FLOW.replace(old, new))
        assert "order" not in {k for k, _ in kinds(vip)}
        assert ("missing", "VIP 用户？") in kinds(vip)
        assert vip.notes == ["设计里的判断「VIP 用户？」在实现里没有，经过它的路走向没有比（实现了这个判断再对照）"]
    # 不经过这个判断的路照样比：设计里"退款成功？"的"是"写成了失败，报得出来
    wrong = cmp_of(REFUND_FLOW.replace(old, new).replace("  否：\n    结局（失败）：退款失败", "  是：\n    结局（失败）：退款失败"))
    assert "order" in {k for k, _ in kinds(wrong)} and ("missing", "VIP 用户？") in kinds(wrong)


def test_openspec_archived_changes_are_listed_last_and_blocks_under_one_heading_get_their_own_titles(tmp_path, capsys):
    """已归档的变更（openspec/changes/archive/）里的 flow 代码块也读：编号 archive/<变更名>、状态"已归档"、排在最后，
    和现在的代码不一致不影响 requirements 命令的退出码。同一个小节里放了几块时，标题用各自的功能线而不是重名的小节标题。"""
    (tmp_path / "refund.py").write_text(REFUND, encoding="utf-8")
    block = "```flow\n功能线：{line}\n" + REFUND_FLOW + "```\n"
    doing = tmp_path / "openspec/changes/add-vip"
    doing.mkdir(parents=True)
    (doing / "design.md").write_text(
        "## D1 设计的流程\n\n" + block.format(line="订单退款") + "\n" + block.format(line="订单退款") + "\n## D2 另一节\n\n"
        + block.format(line="订单退款"), encoding="utf-8")
    old = tmp_path / "openspec/changes/archive/2026-11-01-add-refund"
    old.mkdir(parents=True)
    (old / "design.md").write_text("## 流程\n\n" + block.format(line="早就改名的流程"), encoding="utf-8")
    found = rq.load_requirements(tmp_path)
    assert [(r.id, r.title, r.status, r.archived) for r in found] == [
        ("add-vip", "add-vip：订单退款", "已确认", False),
        ("add-vip#2", "add-vip：订单退款", "已确认", False),
        ("add-vip#3", "add-vip：D2 另一节", "已确认", False),
        ("archive/2026-11-01-add-refund", "2026-11-01-add-refund：流程", "已归档", True)]
    cmp = rq.compare(found[-1], analyze_project(tmp_path))
    assert not cmp.matches and rq.reachable_status(found[-1], cmp) == "已归档"
    assert main(["requirements", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "[已归档]" in out and rq.ARCHIVED_GONE in out and "还没有实现" not in out


NO_RETURN = '''
from pystepkit import workflow, step, condition, outcome

@step(title="查 Key")
def load_key(key_id): return {}

@condition(title="Key 存在？")
def key_exists(key): return bool(key)

@step(title="删除 Key")
def remove_key(key_id): ...

@workflow(title="删除 Key")
def delete_key(key_id):
    key = load_key(key_id)
    if key_exists(key):
        remove_key(key_id)
    else:
        return outcome("failed", title="Key 不存在")
'''
NO_RETURN_FLOW = "步骤：查 Key\n判断：Key 存在？\n  否：\n    结局（失败）：Key 不存在\n步骤：删除 Key\n"


def test_a_function_without_return_matches_a_designed_fall_off_outcome(tmp_path):
    """没有 return 的入口（204 的删除接口）：成功的结局是隐含的"执行到函数末尾"。设计里照这个标题写就对得上，走向也比；
    设计里不写它不算实现多出来；写成别的标题时提示怎么写。"""
    (tmp_path / "keys.py").write_text(NO_RETURN, encoding="utf-8")
    graph = analyze_project(tmp_path)

    def cmp_of(flow: str) -> rq.Comparison:
        r = rq.parse_requirement(rq.render_requirement(rq.Requirement("R001", "删除", "已确认", "删除 Key", "", flow)))
        assert r.errors == []
        return rq.compare(r, graph)

    ok = cmp_of(NO_RETURN_FLOW + "结局（成功）：执行到函数末尾")
    assert ok.matches and ok.notes == [] and ok.outcomes[-1] == ("执行到函数末尾", "ok", "end:implicit")
    assert cmp_of(NO_RETURN_FLOW + "结局（跳过）：执行到函数末尾").differences[0].kind == "kind"
    # 走向照样比：设计里把删除放到了"否"那一支，到不了函数末尾
    wrong = cmp_of("步骤：查 Key\n判断：Key 存在？\n  否：\n    步骤：删除 Key\n    结局（成功）：执行到函数末尾\n结局（失败）：Key 不存在")
    assert "order" in {k for k, _ in kinds(wrong)}
    # 不写成功结局：隐含的结局不算实现里多出来的（原来就是这样）
    assert all(d.kind != "extra" for d in cmp_of(NO_RETURN_FLOW).differences)
    named = cmp_of(NO_RETURN_FLOW + "结局（成功）：已删除")
    assert kinds(named) == [("missing", "已删除")]
    assert "执行到函数末尾" in named.differences[0].text and "outcome" in named.differences[0].text


# ---------- 标题不一样（位置相同） ----------

GROUPS = '''\
from pystepkit import condition, outcome, step, workflow


@step(title="查分组")
def load_group(gid): ...


@condition(title="分组不存在？")
def group_missing(group): ...


@step(title="通知管理员")
def tell_admin(group): ...


@step(title="把分组里的成员和服务 Key 移到未分组并删除分组")
def remove_group(group): ...


@workflow(title="删除分组")
def delete_group(gid):
    group = load_group(gid)
    if group_missing(group):
        return outcome("failed", title="分组不存在")
    tell_admin(group)
    return remove_group(group)
'''
OLD_STEP = "把分组里的成员移到未分组并删除分组"
NEW_STEP = "把分组里的成员和服务 Key 移到未分组并删除分组"
GROUPS_FLOW = f"""\
步骤：查分组
判断：分组不存在？
  是：
    结局（失败）：分组不存在
步骤：通知管理员
步骤：{OLD_STEP}
结局（成功）：返回「{OLD_STEP}」的结果
"""


def groups_cmp(tmp_path, flow: str, code: str = GROUPS) -> rq.Comparison:
    (tmp_path / "groups.py").write_text(code, encoding="utf-8")
    r = rq.parse_requirement(rq.render_requirement(rq.Requirement("R001", "删除分组", "已确认", "删除分组", "", flow)))
    assert r.errors == []
    return rq.compare(r, analyze_project(tmp_path))


def test_a_retitled_step_and_the_outcome_named_after_it_are_one_difference(tmp_path):
    """步骤改了标题、设计没有重画：`return 步骤()` 的结局标题是从步骤标题来的，按标题配对会报成"步骤少一个、多一个，
    结局少一个、多一个"。位置相同、只有标题不一样的合成一处，跟着变的结局并进去；设计的那个结局照样找得到实现里的节点
    （有没有测试走到看得出来）。"""
    cmp = groups_cmp(tmp_path, GROUPS_FLOW)
    [d] = cmp.differences
    assert (d.kind, d.type, d.title) == ("retitled", "step", OLD_STEP) and d.node.startswith("step:")
    assert d.text == (f"标题不一样：设计里的步骤「{OLD_STEP}」，实现里同一个位置上是「{NEW_STEP}」；"
                      f"结局「返回「{OLD_STEP}」的结果」跟着是「返回「{NEW_STEP}」的结果」")
    assert d.folded == [("end", f"返回「{OLD_STEP}」的结果")]
    assert not cmp.matches and cmp.notes == []
    assert cmp.outcomes[-1][:2] == (f"返回「{OLD_STEP}」的结果", "ok") and cmp.outcomes[-1][2].startswith("end:")
    assert groups_cmp(tmp_path, GROUPS_FLOW.replace(OLD_STEP, NEW_STEP)).matches


def test_a_retitled_condition_or_outcome_is_one_difference_and_its_paths_are_still_compared(tmp_path):
    """判断、结局改了标题也一样合成一处；经过它的路照样比走向（不再说"实现里没有这个判断，走向没有比"）。"""
    cond = groups_cmp(tmp_path, GROUPS_FLOW.replace("判断：分组不存在？", "判断：找不到分组？").replace(OLD_STEP, NEW_STEP))
    assert kinds(cond) == [("retitled", "找不到分组？")] and cond.notes == []
    assert "实现里同一个位置上是「分组不存在？」" in cond.differences[0].text and cond.differences[0].node.startswith("cond:")
    end = groups_cmp(tmp_path, GROUPS_FLOW.replace("结局（失败）：分组不存在", "结局（失败）：没有这个分组").replace(OLD_STEP, NEW_STEP))
    assert kinds(end) == [("retitled", "没有这个分组")] and end.differences[0].folded == []
    # 标题不一样、走的分支也不一样：位置不相同，照旧分开报
    other = groups_cmp(tmp_path, GROUPS_FLOW.replace("判断：分组不存在？\n  是：", "判断：找不到分组？\n  否：").replace(OLD_STEP, NEW_STEP))
    assert "retitled" not in {k for k, _ in kinds(other)} and ("missing", "找不到分组？") in kinds(other)


def test_only_nodes_in_the_same_place_count_as_retitled(tmp_path):
    """设计里缺的和实现里多的不在同一个位置（一个在前、一个在后）时照旧分开报；结局的分类不一样的也不算。"""
    moved = groups_cmp(tmp_path, GROUPS_FLOW.replace("步骤：通知管理员\n", "").replace("步骤：查分组\n", "步骤：告诉管理员\n步骤：查分组\n")
                       .replace(OLD_STEP, NEW_STEP))
    assert sorted(kinds(moved)) == [("extra", "通知管理员"), ("missing", "告诉管理员")]
    kind = groups_cmp(tmp_path, GROUPS_FLOW.replace("结局（失败）：分组不存在", "结局（跳过）：没有这个分组").replace(OLD_STEP, NEW_STEP))
    assert sorted(kinds(kind)) == [("extra", "分组不存在"), ("missing", "没有这个分组")]


def test_two_candidates_in_the_same_place_stay_apart_unless_the_outcome_tells_which(tmp_path):
    """同一个位置上实现里多出来两个步骤：分不清设计的那一步是哪个，照旧分开报（宁可认不出，不认错，不按标题像不像猜）。
    设计里"返回这一步的结果"的结局在实现里跟着另一个标题出现时，就知道是哪一个：另一个照旧是多出来的。"""
    two = GROUPS.replace("    tell_admin(group)\n", "    tell_admin(group)\n    write_audit(group)\n").replace(
        '@step(title="通知管理员")', '@step(title="记审计日志")\ndef write_audit(group): ...\n\n\n@step(title="通知管理员")')
    apart = groups_cmp(tmp_path, GROUPS_FLOW.replace("步骤：通知管理员", "步骤：告诉管理员").replace(OLD_STEP, NEW_STEP), two)
    assert sorted(kinds(apart)) == [("extra", "记审计日志"), ("extra", "通知管理员"), ("missing", "告诉管理员")]
    told = groups_cmp(tmp_path, GROUPS_FLOW.replace("步骤：通知管理员\n", "").replace(OLD_STEP, "清空"))
    assert sorted(kinds(told)) == [("extra", "通知管理员"), ("retitled", "清空")]
    assert told.differences[0].folded == [("end", "返回「清空」的结果")]


TINY = '''\
from pystepkit import outcome, step, workflow


@step(title="导出成员名单")
def export(gid): ...


@workflow(title="导出")
def export_members(gid):
    return export(gid)


@workflow(title="清理")
def clean(gid):
    export(gid)
    return outcome("ok", title="清理完了")
'''


def test_without_any_matching_node_only_a_step_with_its_own_outcome_counts_as_retitled(tmp_path):
    """设计的节点一个都没对上时，"位置相同"没有依据，不配（照旧分开报，并提示多半是标题对不上）；只有一步、返回这一步
    的结果的入口例外：结局的标题跟着步骤一起变了，认得出是同一步。"""
    (tmp_path / "tiny.py").write_text(TINY, encoding="utf-8")
    graph = analyze_project(tmp_path)

    def cmp_of(line: str, flow: str) -> rq.Comparison:
        r = rq.parse_requirement(rq.render_requirement(rq.Requirement("R001", "小", "已确认", line, "", flow)))
        assert r.errors == []
        return rq.compare(r, graph)

    own = cmp_of("导出", "步骤：导出名单\n结局（成功）：返回「导出名单」的结果")
    assert kinds(own) == [("retitled", "导出名单")] and own.differences[0].folded == [("end", "返回「导出名单」的结果")]
    loose = cmp_of("清理", "步骤：导出名单\n结局（成功）：都清掉了")
    assert sorted(kinds(loose)) == [("extra", "导出成员名单"), ("extra", "清理完了"), ("missing", "导出名单"), ("missing", "都清掉了")]
    assert "一个都没配上" in loose.notes[0]


# ---------- 删除块、（删除）标题 ----------

def test_a_deletion_block_is_a_requirement_that_checks_the_line_is_gone(tmp_path, shipped, graph):
    """OpenSpec 的 flow 块里 功能线 下面只有一行「删除」：删掉这条功能线。它也是一条需求，对照反过来——代码里没有这条线
    才对得上。「删除」和别的节点混写算读不懂。"""
    root = openspec_project(tmp_path, shipped, "## 账户转账（删除）\n\n```flow\n功能线：账户转账\n删除\n```\n\n"
                            "## 另一条\n\n```flow\n功能线：早就没有的线\n（删除）\n```\n\n"
                            "## 混写\n\n```flow\n功能线：账户转账\n删除\n步骤：参数校验\n```\n")
    _, gone, nothing, mixed = rq.load_requirements(root)
    assert (gone.deletes, gone.items, gone.errors) == (True, [], [])
    assert gone.title == "add-review：账户转账（删除）" and nothing.title == "add-review：另一条（删除）"
    cmp = rq.compare(gone, graph)
    assert not cmp.matches and [d.kind for d in cmp.differences] == ["not_deleted"]
    assert cmp.differences[0].text == "功能线「账户转账」代码里还在（这个变更要删掉它）"
    assert cmp.differences[0].node == "line:transfer_workflow.py::TransferWorkflow.run"
    assert nothing.deletes and rq.compare(nothing, graph).matches and rq.reachable_status(nothing, rq.compare(nothing, graph)) == "已实现"
    assert not mixed.deletes and any("删除" in e for e in mixed.errors)
    assert rq.change_of(gone) == "add-review" and rq.change_of(mixed) == "add-review"


def test_a_deletion_block_not_done_yet_names_the_line_still_in_the_code(tmp_path, shipped, graph):
    """删除块还没删掉时对照结果指向代码里那条线（画布标题能点过去，不说"图上还没有"）；删干净了没有可指的。"""
    root = openspec_project(tmp_path, shipped, "```flow\n功能线：账户转账\n删除\n```\n\n```flow\n功能线：早就没有的线\n删除\n```\n")
    _, still, gone = rq.load_requirements(root)
    cmp = rq.compare(still, graph)
    assert (cmp.line_sid, cmp.line_title) == ("line:transfer_workflow.py::TransferWorkflow.run", "账户转账") and not cmp.matches
    assert rq.compare(gone, graph).line_sid == ""


def test_deletion_headings_are_read_outside_code_fences():
    text = "### 把 Key 转为服务 Key（删除）\n```text\n# 围栏里（删除）\n```\n## 吊销 Key (删除)\n## 删除分组\n"
    assert rq.deletion_headings(text) == ["把 Key 转为服务 Key", "吊销 Key"]


def test_a_deletion_block_with_two_matching_lines_cannot_be_checked(tmp_path):
    """两个 @workflow(title="订单退款")：对上不止一条，没法说删掉了。"""
    (tmp_path / "a.py").write_text(REFUND, encoding="utf-8")
    (tmp_path / "b.py").write_text(REFUND.replace("def refund(", "def refund_again("), encoding="utf-8")
    change = tmp_path / "openspec/changes/drop"
    change.mkdir(parents=True)
    (change / "design.md").write_text("```flow\n功能线：订单退款\n删除\n```\n", encoding="utf-8")
    [r] = rq.load_requirements(tmp_path)
    cmp = rq.compare(r, analyze_project(tmp_path))
    assert [d.text for d in cmp.differences] == ["功能线「订单退款」对上不止一条，没法核对删没删"] and not cmp.matches


# ---------- 已归档的设计：后来被哪个变更改掉了 ----------

def archived(root: Path, change: str, text: str) -> None:
    """openspec/changes/<change>/design.md（change 可以是 archive/<目录>）"""
    folder = root / "openspec/changes" / change
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "design.md").write_text(text, encoding="utf-8")


def flow_md(line: str, flow: str = REFUND_FLOW, heading: str = "流程") -> str:
    return f"## {heading}\n\n```flow\n功能线：{line}\n{flow}```\n\n"


REFUND_LATER = (REFUND_FLOW.replace("    步骤：提交人工审核\n", "").replace("步骤：原路退款\n", "步骤：原路退款\n步骤：通知用户\n")
                .replace("结局（失败）：退款失败", "结局（跳过）：退款失败"))


def by_id(root: Path) -> dict[str, rq.Requirement]:
    return {r.id: r for r in rq.load_requirements(root)}


def test_an_archived_design_points_at_the_change_that_changed_or_deleted_its_line_later(tmp_path):
    """不在 git 里、日期各不相同：a 的订单退款后来在 b 里改过（去掉一步、加一步、一个结局改了分类），再后来在 c 里只写了一个
    "（删除）"小节——删掉了。"""
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-02-b", flow_md("订单退款", REFUND_LATER))
    archived(tmp_path, "archive/2026-01-03-c", "### 订单退款（删除）\n\n整条删掉。\n\n" + flow_md("别的线", "步骤：x\n结局（成功）：好\n"))
    found = by_id(tmp_path)
    a, b, c = found["archive/2026-01-01-a"], found["archive/2026-01-02-b"], found["archive/2026-01-03-c"]
    assert (a.later.next.change, a.later.next.kind, a.later.next.req is b) == ("archive/2026-01-02-b", "changed", True)
    assert a.later.next.file == "openspec/changes/archive/2026-01-02-b/design.md"
    assert (a.later.latest.change, a.later.latest.kind, a.later.latest.req) == ("archive/2026-01-03-c", "deleted", None)
    assert a.later.latest.file == "openspec/changes/archive/2026-01-03-c/design.md"
    assert [(d.kind, d.type, d.title) for d in a.later.differences] == [
        ("later_removed", "step", "提交人工审核"), ("later_added", "step", "通知用户"), ("later_kind", "end", "退款失败")]
    assert [d.text for d in a.later.differences] == [
        "步骤「提交人工审核」后来去掉了", "后来加了步骤「通知用户」", "结局「退款失败」后来改成了跳过（原来是失败）"]
    assert rq.later_text(a) == "后来在 b（2026-01-02）里改过，再后来在 c（2026-01-03）里删掉了"
    assert (b.later.next.kind, b.later.latest, b.later.differences) == ("deleted", None, [])
    assert rq.later_text(b) == "后来在 c（2026-01-03）里删掉了" and c.later is None and rq.later_text(c) == ""
    assert [rq.change_label(x) for x in ("archive/2026-12-10-rework-service-keys", "specs/api-keys", "archive/nodate")] == [
        "rework-service-keys（2026-12-10）", "specs/api-keys", "nodate"]


def test_a_later_change_with_a_deletion_block_points_at_that_block(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-02-b", flow_md("订单退款", REFUND_LATER))
    archived(tmp_path, "archive/2026-01-02-b-more", "")  # 没有 flow 的变更不算
    archived(tmp_path, "archive/2026-01-03-c", "```flow\n功能线：订单退款\n删除\n```\n")
    found = by_id(tmp_path)
    a = found["archive/2026-01-01-a"]
    assert a.later.latest.req is found["archive/2026-01-03-c"] and a.later.latest.kind == "deleted"
    assert rq.later_text(a) == "后来在 b（2026-01-02）里改过，再后来在 c（2026-01-03）里删掉了"


def test_mentions_in_prose_are_not_later_changes_and_in_progress_changes_only_add_a_note(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-02-b", "订单退款这条线只改了内容，没有 flow 块。\n\n## 订单退款\n\n不重画。\n")
    archived(tmp_path, "add-vip", flow_md("订单退款", REFUND_LATER))
    latest = by_id(tmp_path)["archive/2026-01-01-a"]
    assert latest.later is None and latest.also_changing == ["add-vip"] and latest.unordered == []


def test_a_flow_block_in_specs_is_newer_than_every_archived_change(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    spec = tmp_path / "openspec/specs/refund/spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(flow_md("订单退款", REFUND_LATER), encoding="utf-8")
    found = by_id(tmp_path)
    assert found["archive/2026-01-01-a"].later.next.change == "specs/refund" and found["specs/refund"].later is None
    assert rq.later_text(found["archive/2026-01-01-a"]) == "后来在 specs/refund 里改过"


def test_two_versions_with_the_same_nodes_or_an_unreadable_later_one_say_so(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款") + flow_md("退款二", heading="二"))
    archived(tmp_path, "archive/2026-01-02-b", flow_md("订单退款") + flow_md("退款二", "乱写\n", heading="二"))
    found = by_id(tmp_path)
    same, broken_next = found["archive/2026-01-01-a"], found["archive/2026-01-01-a#2"]
    assert same.later.differences == [] and same.later.notes == ["后来在 b（2026-01-02）重画过，节点没有变化（走向的变化这里不比）"]
    assert broken_next.later.differences == [] and broken_next.later.notes == ["后来在 b（2026-01-02）改过，那一版读不懂，比不了"]


# ---------- 正文里写的改名、删除 ----------

OLD = {rq._norm(t): t for t in ("订单退款", "按金额自动退款", "退款列表", "账户转账")}
NEW = {rq._norm(t): t for t in ("订单退款和补偿", "自动退款", "订单详情")}


def test_prose_renames_need_the_old_line_before_and_the_new_line_after_the_word():
    ev = rq.prose_events("- 「订单退款」改名为「订单退款和补偿」，整条重写：\n", OLD, NEW)
    assert ev == [("renamed", "订单退款", "订单退款和补偿", "「订单退款」改名为「订单退款和补偿」，整条重写：")]
    text = "- 按金额自动退款：走向不变。原来只看金额，所以功能线改名为“自动退款”，第一步改了。\n"
    assert [e[:3] for e in rq.prose_events(text, OLD, NEW)] == [("renamed", "按金额自动退款", "自动退款")]  # 被包住的"自动退款"不算


def test_step_renames_and_plain_mentions_are_not_line_renames():
    assert rq.prose_events("- 「订单退款」：唯一的步骤改名为「原路退款并通知」。\n", OLD, NEW) == []
    assert rq.prose_events("- 订单退款、账户转账改名为「订单退款和补偿」\n", OLD, NEW) == []  # 两个旧名字：不下结论
    assert rq.prose_events("订单退款这条线只改了内容。\n", OLD, NEW) == []


def test_prose_deletions_under_a_lead_in_or_in_one_sentence():
    text = "删除一条功能线：\n\n- 退款列表（`GET /api/refunds`）：并进「订单详情」。\n- 账户转账、订单退款：都留着。\n\n别的段落。\n"
    assert [e[:2] for e in rq.prose_events(text, OLD, NEW)] == [("deleted", "退款列表")]
    assert [e[:2] for e in rq.prose_events("- 删掉功能线「退款列表」，并进订单详情。\n", OLD, NEW)] == [("deleted", "退款列表")]
    assert rq.prose_events("```text\n删除一条功能线：\n- 退款列表\n```\n", OLD, NEW) == []  # 围栏里的不看
    assert rq.prose_events("- 「订单退款」：功能线走向不变，删掉了步骤「提交人工审核」。\n", OLD, NEW) == []  # 删的是步骤


def test_other_ways_of_writing_a_line_rename_are_read_too():
    for s in ("- 订单退款：改名为订单退款和补偿。\n", "- 功能线「订单退款」改名为「订单退款和补偿」\n",
              "- 「订单退款」这条功能线更名为「订单退款和补偿」。\n", "「订单退款」改名「订单退款和补偿」\n"):
        assert [e[:3] for e in rq.prose_events(s, OLD, NEW)] == [("renamed", "订单退款", "订单退款和补偿")], s


def test_renames_of_functions_fields_or_steps_and_saying_no_rename_are_not_line_renames():
    for s in ("- 账户转账：把 _check 函数改名为 check_balance，订单详情不受影响。\n",
              "- 订单退款：响应里的 amount 字段重命名为 total，和订单详情保持一致。\n",
              "- 订单退款：步骤「查询订单」改名为「读取订单详情」。\n",
              "- 订单退款：功能线上的步骤「查询」改名为「订单详情」。\n",
              "- 订单退款没有改名，新增了自动退款。\n",
              "- 订单退款这条功能线不改名；另外新加一条功能线自动退款。\n",
              "- 订单退款：内部函数调整，改名为「订单详情」。\n",
              "- 订单退款改名为订单退款和补偿两条。\n"):
        assert rq.prose_events(s, OLD, NEW) == [], s


def test_deleting_steps_or_saying_no_deletion_are_not_line_deletions():
    for s in ("- 订单退款：去掉功能线上的「人工审核」判断。\n",
              "- 删掉功能线「订单退款」里的步骤「人工审核」。\n",
              "- 订单退款：没有删除功能线，只是拆成两步。\n",
              "- 订单退款：删除功能线「旧的批量退款」，它早就不用了。\n",
              "- 删除一条功能线，订单退款保留。\n"):
        assert rq.prose_events(s, OLD, NEW) == [], s


def test_a_deletion_lead_in_counts_only_top_level_items_that_do_not_keep_the_line():
    text = ("删除一条功能线：\n\n- 退款列表：并进订单详情。\n  - 订单退款：它的入口改到订单详情。\n"
            "- 账户转账：不动。\n")
    assert [e[:2] for e in rq.prose_events(text, OLD, NEW)] == [("deleted", "退款列表")]
    two = "删除一条功能线：\n\n- 退款列表：并进订单详情。\n- 账户转账：并进订单详情。\n"
    assert rq.prose_events(two, OLD, NEW) == []  # 说一条、认出两条：不下结论
    assert len(rq.prose_events(two.replace("一条", "几条"), OLD, NEW)) == 2
    reasons = "删除功能线「退款列表」，原因如下：\n\n- 订单退款已经能列出退款了。\n"
    assert [e[:2] for e in rq.prose_events(reasons, OLD, NEW)] == [("deleted", "退款列表")]  # 原因不是要删的线


def test_prose_units_split_items_paragraphs_and_headings_outside_fences():
    text = ("## 改动\n\n第一段\n接着第一段\n\n- 一项\n  折行的续行\n  - 缩进的子项\n1. 编号项\n\n```text\n- 围栏里\n```\n"
            "末尾一段\n")
    assert rq.prose_units(text) == [("heading", "改动"), ("para", "第一段 接着第一段"), ("item", "一项 折行的续行"),
                                    ("subitem", "缩进的子项"), ("item", "编号项"), ("para", "末尾一段")]


def test_an_archived_design_is_linked_through_a_rename_or_deletion_written_in_prose(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款") + flow_md("退款列表", "步骤：读取退款\n结局（成功）：返回\n", "列表"))
    archived(tmp_path, "archive/2026-01-02-b", flow_md("订单退款和补偿", REFUND_LATER))
    (tmp_path / "openspec/changes/archive/2026-01-02-b/proposal.md").write_text(
        "- 「订单退款」改名为「订单退款和补偿」：多一步通知。\n\n删除一条功能线：\n\n- 退款列表：并进订单详情。\n", encoding="utf-8")
    found = by_id(tmp_path)
    a, lst = found["archive/2026-01-01-a"], found["archive/2026-01-01-a#2"]
    n = a.later.next
    assert (n.change, n.kind, n.to, n.req is found["archive/2026-01-02-b"]) == ("archive/2026-01-02-b", "renamed", "订单退款和补偿", True)
    assert n.evidence == "「订单退款」改名为「订单退款和补偿」：多一步通知。" and n.file.endswith("2026-01-02-b/proposal.md")
    assert (lst.later.next.kind, lst.later.next.req, lst.later.next.evidence) == ("deleted", None, "退款列表：并进订单详情。")


def test_blocks_win_over_prose_in_the_same_change(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-02-b", flow_md("订单退款", REFUND_LATER) + flow_md("订单退款和补偿", REFUND_FLOW, "新")
             + "「订单退款」改名为「订单退款和补偿」\n")
    assert by_id(tmp_path)["archive/2026-01-01-a"].later.next.kind == "changed"  # b 还有订单退款的 flow 块：不是改名


def test_the_chain_follows_renames_to_the_newest_version_and_history_starts_at_the_first(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("按金额自动退款"))
    archived(tmp_path, "archive/2026-01-02-b", flow_md("自动退款", REFUND_LATER)
             + "- 按金额自动退款：走向不变，所以功能线改名为“自动退款”。\n")
    archived(tmp_path, "archive/2026-01-03-c", flow_md("自动退款"))
    archived(tmp_path, "archive/2026-01-04-d", flow_md("自动退款和补偿", REFUND_LATER) + "「自动退款」改名为「自动退款和补偿」\n")
    found = by_id(tmp_path)
    a, b, c, d = (found[f"archive/2026-01-0{i}-{x}"] for i, x in ((1, "a"), (2, "b"), (3, "c"), (4, "d")))
    assert (a.later.next.change, a.later.latest.change) == ("archive/2026-01-02-b", "archive/2026-01-04-d")
    assert rq.later_text(a) == "后来在 b（2026-01-02）里改名为「自动退款」；最新的一版在 d（2026-01-04）"
    assert any(n.startswith("是按 b（2026-01-02）的正文认出来的：「按金额自动退款：") for n in a.later.notes)
    assert rq.later_text(c) == "后来在 d（2026-01-04）里改名为「自动退款和补偿」" and d.later is None
    for r in (a, b, c, d):  # 从哪一版打开都是同一条链
        assert [(s.change[-1], s.kind, s.title) for s in r.history] == [
            ("a", "first", "按金额自动退款"), ("b", "renamed", "自动退款"), ("c", "changed", "自动退款"), ("d", "renamed", "自动退款和补偿")]
        assert [s.req is r for s in r.history].count(True) == 1
    assert [(x.kind, x.title) for x in c.history[1].differences] == [(x.kind, x.title) for x in rq.design_differences(a.items, b.items)]
    assert rq.history_text(c) == ("a（2026-01-01）→ b（2026-01-02，改名为「自动退款」）→ c（2026-01-03，改过，这一版）"
                                  "→ d（2026-01-04，改名为「自动退款和补偿」）")


def test_history_ends_at_a_deletion_and_is_empty_for_a_single_version(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-02-b", "```flow\n功能线：订单退款\n删除\n```\n")
    archived(tmp_path, "archive/2026-01-03-c", flow_md("账户转账"))
    found = by_id(tmp_path)
    assert [s.kind for s in found["archive/2026-01-01-a"].history] == ["first", "deleted"]
    assert found["archive/2026-01-03-c"].history == [] and rq.history_text(found["archive/2026-01-03-c"]) == ""


def test_a_line_deleted_and_made_again_has_its_own_history_from_where_it_was_made_again(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-02-b", "```flow\n功能线：订单退款\n删除\n```\n")
    archived(tmp_path, "archive/2026-01-03-c", flow_md("订单退款", REFUND_LATER))
    archived(tmp_path, "archive/2026-01-04-d", flow_md("订单退款和补偿") + "「订单退款」改名为「订单退款和补偿」\n")
    found = by_id(tmp_path)
    again = [("archive/2026-01-03-c", "first"), ("archive/2026-01-04-d", "renamed")]
    assert [(s.change, s.kind) for s in found["archive/2026-01-03-c"].history] == again
    assert [(s.change, s.kind) for s in found["archive/2026-01-04-d"].history] == again
    assert [(s.change, s.kind) for s in found["archive/2026-01-01-a"].history] == [
        ("archive/2026-01-01-a", "first"), ("archive/2026-01-02-b", "deleted")]  # 删掉之前的那条到删掉为止


def test_a_long_sentence_is_cut_in_the_note_and_specs_get_the_history_too(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-02-b", flow_md("订单退款和补偿")
             + "「订单退款」改名为「订单退款和补偿」，" + "因为要补偿" * 20 + "\n")
    spec = tmp_path / "openspec/specs/refund/spec.md"
    spec.parent.mkdir(parents=True)
    spec.write_text(flow_md("订单退款和补偿", REFUND_LATER), encoding="utf-8")
    found = by_id(tmp_path)
    [note] = [n for n in found["archive/2026-01-01-a"].later.notes if n.startswith("是按")]
    assert note.endswith("…」") and len(note.split("「", 1)[1]) == 80 + 2
    assert [(s.change, s.kind) for s in found["specs/refund"].history] == [
        ("archive/2026-01-01-a", "first"), ("archive/2026-01-02-b", "renamed"), ("specs/refund", "changed")]
    assert rq.history_text(found["specs/refund"]).endswith("→ specs/refund（改过，这一版）")


def test_one_old_line_read_two_ways_in_the_same_change_is_left_alone(tmp_path):
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-02-b", flow_md("订单退款和补偿", REFUND_LATER) + flow_md("自动退款", REFUND_FLOW, "二")
             + "「订单退款」改名为「订单退款和补偿」\n\n「订单退款」改名为「自动退款」\n")
    assert by_id(tmp_path)["archive/2026-01-01-a"].later is None


def git(root: Path, *args: str, when: str | None = None) -> None:
    env = {**os.environ, "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when} if when else None
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null",
                    *args], cwd=root, check=True, capture_output=True, env=env)


def test_same_day_changes_are_ordered_by_first_commit_and_unordered_when_git_cannot_tell(tmp_path):
    """同一天归档的：按目录第一次进 git 的时间排（git mv 搬进 archive/ 的按搬进来那次算）；没提交的最新；同一个提交里的
    分不清先后——互相记在 unordered，谁也不算谁的后来。"""
    git(tmp_path, "init", "-q")
    archived(tmp_path, "archive/2026-01-01-zeta", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-01-o", flow_md("退款二"))
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "zeta o", when="2026-01-01T10:00:00+0800")
    archived(tmp_path, "archive/2026-01-01-alpha", flow_md("订单退款", REFUND_LATER))
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "alpha", when="2026-01-01T11:00:00+0800")
    archived(tmp_path, "mu", flow_md("订单退款"))
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "mu", when="2026-01-01T09:00:00+0800")
    git(tmp_path, "mv", "openspec/changes/mu", "openspec/changes/archive/2026-01-01-mu")
    git(tmp_path, "commit", "-qm", "archive mu", when="2026-01-01T12:00:00+0800")
    archived(tmp_path, "archive/2026-01-01-p", flow_md("退款二", REFUND_LATER))
    archived(tmp_path, "archive/2026-01-01-q", flow_md("退款二"))
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "p q", when="2026-01-01T13:00:00+0800")
    archived(tmp_path, "archive/2026-01-01-beta", flow_md("订单退款", REFUND_LATER))  # 不提交
    times = rq.archive_times(tmp_path)
    assert set(times) == {"2026-01-01-zeta", "2026-01-01-o", "2026-01-01-alpha", "2026-01-01-mu", "2026-01-01-p", "2026-01-01-q"}
    assert times["2026-01-01-zeta"] < times["2026-01-01-alpha"] < times["2026-01-01-mu"] < times["2026-01-01-p"] == times["2026-01-01-q"]
    f = by_id(tmp_path)
    zeta, alpha, mu, beta = (f[f"archive/2026-01-01-{n}"] for n in ("zeta", "alpha", "mu", "beta"))
    assert (zeta.later.next.change, zeta.later.latest.change) == ("archive/2026-01-01-alpha", "archive/2026-01-01-beta")
    assert alpha.later.next.change == "archive/2026-01-01-mu" and mu.later.next.change == "archive/2026-01-01-beta"
    assert mu.unordered == [] and beta.later is None
    o, p, q = (f[f"archive/2026-01-01-{n}"] for n in ("o", "p", "q"))
    assert (o.later.next.change, o.later.latest) == ("archive/2026-01-01-p", None)
    assert p.later is None and q.later is None and p.unordered == ["q（2026-01-01）"] and q.unordered == ["p（2026-01-01）"]
    outside = tmp_path.parent / f"{tmp_path.name}-norepo"
    outside.mkdir()
    assert rq.archive_times(outside) is None


def test_without_git_same_day_changes_are_unordered(tmp_path):
    archived(tmp_path, "archive/2026-01-01-b", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款", REFUND_LATER))
    f = by_id(tmp_path)
    a, b = f["archive/2026-01-01-a"], f["archive/2026-01-01-b"]
    assert a.later is None and b.later is None and a.unordered == ["b（2026-01-01）"] and b.unordered == ["a（2026-01-01）"]


def test_archive_times_work_when_the_project_is_a_subdirectory_of_the_repository(tmp_path):
    git(tmp_path, "init", "-q")
    archived(tmp_path / "svc", "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path / "other", "archive/2026-01-01-x", flow_md("订单退款"))
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "a", when="2026-01-01T10:00:00+0800")
    assert set(rq.archive_times(tmp_path / "svc")) == {"2026-01-01-a"}


def test_archive_times_see_the_root_commit_even_when_git_config_hides_it(tmp_path):
    """log.showRoot=false 时 git log 不列根提交的文件：归档目录不能因此被当成没提交（算最新，先后就说反了）。"""
    git(tmp_path, "init", "-q")
    git(tmp_path, "config", "log.showRoot", "false")
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-qm", "a", when="2026-01-01T10:00:00+0800")
    assert set(rq.archive_times(tmp_path)) == {"2026-01-01-a"}


def test_cli_says_when_same_day_changes_cannot_be_ordered_and_when_an_open_change_also_touches_the_line(tmp_path, capsys):
    (tmp_path / "refund.py").write_text(REFUND, encoding="utf-8")
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-01-b", flow_md("订单退款", REFUND_LATER))
    archived(tmp_path, "open", flow_md("订单退款"))
    main(["requirements", str(tmp_path)])
    out = capsys.readouterr().out
    assert "  注意：同一天归档的 b（2026-01-01）也写了这条线，分不清哪个在后\n" in out
    assert "  注意：同一天归档的 a（2026-01-01）也写了这条线，分不清哪个在后\n" in out
    assert out.count("  注意：进行中的变更 open 也在改这条线\n") == 2


def test_cli_says_which_later_change_changed_an_archived_design_and_flags_drift_in_the_newest(tmp_path, capsys):
    (tmp_path / "refund.py").write_text(REFUND, encoding="utf-8")
    archived(tmp_path, "archive/2026-01-01-a", flow_md("订单退款"))
    archived(tmp_path, "archive/2026-01-02-b", flow_md("订单退款", REFUND_FLOW.replace("步骤：原路退款\n", "步骤：原路退款\n步骤：通知用户\n")))
    archived(tmp_path, "drop", "```flow\n功能线：别的线\n删除\n```\n")
    assert main(["requirements", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "  后来在 b（2026-01-02）里改过\n" in out
    assert f"  （已归档的最新一版：{rq.ARCHIVED_DRIFT}；不影响退出码）" in out
    assert "  删掉功能线「别的线」：代码里已经没有了" in out


def test_the_retired_wording_that_archived_mismatches_are_no_problem_is_gone_from_every_surface():
    """已归档的不一致原来说"不算问题、不用照着改代码"；现在说可能是设计过时了、告诉用户由用户定。命令行、MCP、网页不能还留着旧说法。"""
    repo = Path(__file__).resolve().parents[2]
    hits = [p.relative_to(repo).as_posix() for d in ("core/src", "server/src", "web/src") for p in (repo / d).rglob("*")
            if p.suffix in {".py", ".ts", ".vue"} and any(w in p.read_text(encoding="utf-8") for w in ("不一致不算问题", "不用照着改代码"))]
    assert hits == []
