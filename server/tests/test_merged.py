"""合起来看的测试情况（merged）：运行的种类、线的指纹。"""

from __future__ import annotations

import json
import shlex
import shutil
import sqlite3
import sys
import threading
from pathlib import Path

import pytest
from pystepmap.analyze import analyze_project
from pystepmap.model import from_json
from pystepmap_server.flows import add_project, reanalyze_project
from pystepmap_server.merged import (
    MergedView,
    line_print,
    line_prints,
    merged_view,
    run_kind,
)
from pystepmap_server.shared import uncovered_of
from pystepmap_server.store import Store
from pystepmap_server.testflows import run_project_tests

TRANSFER = Path(__file__).resolve().parents[2] / "examples" / "transfer"
TRANSFER_LINE = "line:transfer_workflow.py::TransferWorkflow.run"
FEE_LINE = "line:extra.py::quote_fee"
# 第二条线：quote_fee 直接调用 fee_of（转账示例里的）和 scaled，scaled 再调用 rate（离 quote_fee 两层）
EXTRA = """
from pystepkit import outcome, workflow
from transfer_workflow import fee_of


def rate():
    return 1


def scaled(amount):
    return amount * rate()


@workflow(title="算手续费")
def quote_fee(amount):
    if fee_of(scaled(amount)) > 10:
        return outcome("ok", title="手续费较高")
    return outcome("ok", title="手续费正常")
"""


EXTRA_TEST = """
from decimal import Decimal

from extra import quote_fee


def test_normal_fee():
    assert quote_fee(Decimal("1"))["title"] == "手续费正常"
"""
LIMIT = "超过单笔限额，已拒绝"  # 转账示例的测试故意没走到的结局


@pytest.fixture
def two_lines(tmp_path) -> Path:
    """转账示例的副本加一条"算手续费"的线（extra.py，两个结局），tests/test_extra.py 只测"手续费正常"那条。"""
    root = tmp_path / "two"
    shutil.copytree(TRANSFER, root, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    (root / "extra.py").write_text(EXTRA, encoding="utf-8")
    (root / "tests" / "test_extra.py").write_text(EXTRA_TEST, encoding="utf-8")
    return root


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "pystepmap-home" / "pystepmap.db")


def edit(root: Path, rel: str, old: str, new: str) -> None:
    path = root / rel
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, old
    path.write_text(text.replace(old, new), encoding="utf-8")


def prints(root: Path) -> dict[str, str]:
    graph = analyze_project(root)
    return line_prints(graph, root, [TRANSFER_LINE, FEE_LINE])


def test_run_kind():
    assert [run_kind({"scope": s}) for s in (None, {"kind": "cli"}, {"line": "line:x"})] == ["full", "cli", "line"]


def test_line_print_changes_with_the_source_of_entries_and_direct_callees_only(two_lines):
    """线的指纹看入口函数和它们直接调用的那一层函数的源码：改了就变；更深处的函数改了不变。"""
    first = prints(two_lines)
    assert set(first) == {TRANSFER_LINE, FEE_LINE} and first[TRANSFER_LINE] != first[FEE_LINE]
    edit(two_lines, "extra.py", "> 10:", "> 11:")  # 入口函数里的一个常量
    second = prints(two_lines)
    assert second[FEE_LINE] != first[FEE_LINE] and second[TRANSFER_LINE] == first[TRANSFER_LINE]
    edit(two_lines, "extra.py", "return amount * rate()", "return rate() * amount")  # quote_fee 直接调用的
    third = prints(two_lines)
    assert third[FEE_LINE] != second[FEE_LINE] and third[TRANSFER_LINE] == second[TRANSFER_LINE]
    edit(two_lines, "extra.py", "    return 1\n", "    return 2\n")  # rate：离 quote_fee 两层
    assert prints(two_lines) == third
    edit(two_lines, "transfer_workflow.py", '"""手续费：千分之一', '"""手续费：0.1%')  # fee_of：quote_fee 直接调用，转账两层
    fourth = prints(two_lines)
    assert fourth[FEE_LINE] != third[FEE_LINE] and fourth[TRANSFER_LINE] == third[TRANSFER_LINE]


def test_a_line_whose_file_cannot_be_read_has_no_print(two_lines):
    graph = analyze_project(two_lines)
    line = next(ln for ln in graph.lines if ln.sid == FEE_LINE)
    assert line_print(graph, two_lines, line) is not None
    (two_lines / "extra.py").unlink()
    assert line_print(graph, two_lines, line) is None
    assert set(line_prints(graph, two_lines, [TRANSFER_LINE, FEE_LINE, "line:nope.py::x"])) == {TRANSFER_LINE}


# ---------- 合起来看 ----------

NEW_BRANCH = '''        if req.memo == "新分支":
            return outcome("skipped", title="新加的结局")

'''
LIMIT_BRANCH = '''        if self.exceeds_single_limit(req):
            await self.reject(req, "超过单笔限额")
            return outcome("failed", title="超过单笔限额，已拒绝", reason="超过单笔限额")

'''
BALANCE = "        balance = await self.load_balance(req)\n"


def use_tests(store: Store, pid: str, path: str) -> None:
    command = f"{shlex.quote(sys.executable)} -m pytest {path} -q -p no:cacheprovider"
    store.set_test_command(pid, command)
    assert store.confirm_test_command(pid, command)


def run_tests(store: Store, pid: str, path: str) -> int:
    use_tests(store, pid, path)
    r = run_project_tests(store, pid, cancel=threading.Event())
    assert r["kind"] == "ok", r
    return r["run_id"]


def full_run(store: Store, root: Path, path: str = "tests/test_transfer.py") -> tuple[str, int]:
    """添加项目，在平台上跑一次全量（测试命令只跑 path）。"""
    pid = add_project(store, str(root), None, None)["project_id"]
    return pid, run_tests(store, pid, path)


def add_partial_run(store: Store, pid: str, path: str) -> int:
    """命令行的部分运行：真的跑一次（路径、函数索引、线的指纹都是真的），再把范围改成 {"kind": "cli"}。"""
    rid = run_tests(store, pid, path)
    with sqlite3.connect(store.path) as con:
        con.execute("UPDATE runs SET scope_json = ? WHERE id = ?", (json.dumps({"kind": "cli"}), rid))
    return rid


def view(store: Store, pid: str, root: Path) -> MergedView | None:
    aid = store.latest_analysis(pid)["id"]
    graph = from_json(store.graph_json(aid))
    return merged_view(store, pid, aid, graph, root, lambda rid: uncovered_of(store, pid, rid, aid, graph))


def missed(v: MergedView, line: str | None) -> list[str]:
    return [o.title for o in v.outcomes(line) if not o.uncertain]


def test_no_runs_no_view(store, two_lines):
    pid = add_project(store, str(two_lines), None, None)["project_id"]
    assert view(store, pid, two_lines) is None


def test_full_base_only(store, two_lines):
    pid, rid = full_run(store, two_lines)
    v = view(store, pid, two_lines)
    assert v.base["id"] == rid and v.partials == [] and not v.older_pruned
    assert v.line_state(FEE_LINE).state == "none" and v.line_state(FEE_LINE).last_run is None
    state = v.line_state(TRANSFER_LINE)
    assert (state.state, state.last_run, state.missed) == ("ok", rid, 1)
    assert missed(v, TRANSFER_LINE) == [LIMIT]
    assert v.basis_text().startswith(f"全量 #{rid}（") and "部分运行" not in v.basis_text()
    with pytest.raises(LookupError):
        v.outcomes("line:nope.py::x")


def test_a_partial_run_adds_coverage_without_removing_any(store, two_lines):
    """只跑 extra 的部分运行：算手续费那条线有了测试，转账那条线的结局不因为它没执行转账就变成"没走到"。"""
    pid, base = full_run(store, two_lines)
    partial = add_partial_run(store, pid, "tests/test_extra.py")
    v = view(store, pid, two_lines)
    assert [r["id"] for r in v.partials] == [partial]
    assert v.line_state(FEE_LINE).state == "ok" and v.line_state(FEE_LINE).missed == 1
    assert v.line_state(FEE_LINE).last_run == partial and v.line_state(TRANSFER_LINE).last_run == base
    assert missed(v, FEE_LINE) == ["手续费较高"] and missed(v, TRANSFER_LINE) == [LIMIT]
    assert v.basis_text().endswith("）+ 之后 1 次部分运行")
    assert set(v.states()) >= {FEE_LINE, TRANSFER_LINE} and v.states()[FEE_LINE] == v.line_state(FEE_LINE)


def test_partial_runs_do_not_turn_uncertain_into_missed(store, two_lines):
    """全量之后转账多了一个结局（那次运行里还没有：说不准）；之后只跑 extra 的部分运行没执行转账，不下结论：仍说不准。"""
    pid, _ = full_run(store, two_lines)
    edit(two_lines, "transfer_workflow.py", BALANCE, NEW_BRANCH + BALANCE)
    add_partial_run(store, pid, "tests/test_extra.py")
    v = view(store, pid, two_lines)
    [new] = [o for o in v.outcomes(TRANSFER_LINE) if o.title == "新加的结局"]
    assert new.uncertain and new.added
    assert missed(v, TRANSFER_LINE) == [LIMIT]


def test_changed_line_is_stale_until_run_again(store, two_lines):
    pid, _ = full_run(store, two_lines)
    add_partial_run(store, pid, "tests/test_extra.py")
    assert view(store, pid, two_lines).line_state(FEE_LINE).state == "ok"
    edit(two_lines, "extra.py", "> 10:", "> 11:")
    v = view(store, pid, two_lines)
    assert v.line_state(FEE_LINE).state == "stale" and v.line_state(TRANSFER_LINE).state == "ok"
    again = add_partial_run(store, pid, "tests/test_extra.py")
    v = view(store, pid, two_lines)
    assert v.line_state(FEE_LINE).state == "ok" and v.line_state(FEE_LINE).last_run == again


def test_a_run_saved_without_prints_is_never_stale(store, two_lines):
    """这次改动之前存的运行没有线的指纹：不知道就不标。"""
    pid, rid = full_run(store, two_lines)
    with sqlite3.connect(store.path) as con:
        summary = json.loads(con.execute("SELECT summary_json FROM runs WHERE id = ?", (rid,)).fetchone()[0])
        summary.pop("line_prints")
        con.execute("UPDATE runs SET summary_json = ? WHERE id = ?", (json.dumps(summary), rid))
    edit(two_lines, "transfer_workflow.py", "编排方法：只写走向。", "编排方法：只写走向！")
    assert view(store, pid, two_lines).line_state(TRANSFER_LINE).state == "ok"


def test_only_partial_runs(store, two_lines):
    pid = add_project(store, str(two_lines), None, None)["project_id"]
    add_partial_run(store, pid, "tests/test_extra.py")
    v = view(store, pid, two_lines)
    assert v.base is None and v.basis_text() == "还没跑过全量，只看了 1 次部分运行"
    assert v.line_state(TRANSFER_LINE).state == "none" and v.line_state(FEE_LINE).state == "ok"
    assert LIMIT in missed(v, TRANSFER_LINE) and "转账完成" in missed(v, TRANSFER_LINE)  # 没有测试走过：都没走到


def test_split_for_run(store, two_lines):
    """一次部分运行自己的没走到的里，分出合起来也没走到的和由别的运行走到的个数。"""
    pid, _ = full_run(store, two_lines)
    partial = add_partial_run(store, pid, "tests/test_extra.py")
    v = view(store, pid, two_lines)
    aid = store.latest_analysis(pid)["id"]
    own = uncovered_of(store, pid, partial, aid).outcomes(TRANSFER_LINE)  # 没执行转账：转账的结局全列着
    assert len(own) > 1
    rows, elsewhere = v.split_for_run(partial, TRANSFER_LINE)
    assert [o.title for o in rows] == [LIMIT] and elsewhere == len(own) - 1
    rows, elsewhere = v.split_for_run(partial, FEE_LINE)
    assert [o.title for o in rows] == ["手续费较高"] and elsewhere == 0
    assert v.split_for_run(partial, None)[1] == len(own) - 1


def test_tests_on_line_prefers_the_newest_record(store, two_lines):
    """同一个测试取最新那次的记录：后来不再走这条线的测试不算。"""
    pid, _ = full_run(store, two_lines)
    add_partial_run(store, pid, "tests/test_extra.py")
    v = view(store, pid, two_lines)
    assert v.tests_on_line(FEE_LINE) == ["tests/test_extra.py::test_normal_fee"]
    on_transfer = v.tests_on_line(TRANSFER_LINE)
    assert len(on_transfer) == 6 and all(t.startswith("tests/test_transfer.py::") for t in on_transfer)
    edit(two_lines, "tests/test_extra.py", '    assert quote_fee(Decimal("1"))["title"] == "手续费正常"',
         "    assert Decimal(1) and quote_fee")
    add_partial_run(store, pid, "tests/test_extra.py")
    v = view(store, pid, two_lines)
    assert v.tests_on_line(FEE_LINE) == [] and v.line_state(FEE_LINE).state == "ok"  # 更早那次走过它


def test_outcome_removed_after_the_run_is_not_reported_covered(store, two_lines):
    """运行之后删掉的结局不在合起来的结果里，也不算没走到；新加的结局是 added。"""
    pid, _ = full_run(store, two_lines)
    edit(two_lines, "transfer_workflow.py", LIMIT_BRANCH, NEW_BRANCH)
    assert reanalyze_project(store, pid)["kind"] == "ok"
    v = view(store, pid, two_lines)
    assert LIMIT not in [o.title for o in v.outcomes(TRANSFER_LINE)] and v.line_state(TRANSFER_LINE).missed == 0
    [new] = [o for o in v.outcomes(TRANSFER_LINE) if o.title == "新加的结局"]
    assert new.uncertain and new.added
