"""失败的运行后来怎么样了：followup.py 的规则（纯函数，手写运行和结果）和按运行列表的缓存。"""

from __future__ import annotations

from pystepmap_server.followup import followups, followups_for
from pystepmap_server.store import NewAnalysis, NewRun, Store


def run(rid, status="tests_failed", command="pytest -q", scope=None, tests=1):
    return {"id": rid, "status": status, "command": command, "scope": scope, "summary": {"tests": tests}}


def test_a_failed_test_is_fixed_by_the_first_later_run_where_it_passed():
    runs = [run(3, "ok"), run(2), run(1)]
    oc = {1: [("t.py::a", "failed"), ("t.py::b", "failed")], 2: [("t.py::a", "failed"), ("t.py::b", "passed")],
          3: [("t.py::a", "passed")]}
    f = followups(runs, oc)
    assert f.after[1] == {"state": "fixed", "by": 3} and f.after[2] == {"state": "fixed", "by": 3}
    assert f.after.get(3) is None and (f.still_failing, f.count) == ([], 0)


def test_a_test_nobody_ran_again_stays_open_and_counts_once_at_its_newest_failure():
    runs = [run(3, "ok", scope={"kind": "cli"}), run(2), run(1)]
    oc = {1: [("t.py::a", "failed")], 2: [("t.py::a", "error")], 3: [("t.py::other", "passed")]}
    f = followups(runs, oc)
    assert f.after[1] == {"state": "open", "open": ["t.py::a"], "open_count": 1}
    assert (f.still_failing, f.count) == ([{"test": "t.py::a", "run": 2}], 1)


def test_a_later_full_run_without_the_test_or_a_run_of_the_broken_file_settles_it():
    runs = [run(3, "ok", tests=5), run(2, "ok", scope={"kind": "cli"}), run(1)]
    oc = {1: [("t.py::gone", "failed"), ("bad.py", "error")], 2: [("bad.py::x", "passed")], 3: [("t.py::y", "passed")]}
    assert followups(runs, oc).after[1] == {"state": "fixed", "by": 3}


def test_a_full_run_that_collected_nothing_or_did_not_finish_does_not_settle_a_missing_test():
    runs = [run(4, "error"), run(3, "ok", tests=0), run(2, "timeout"), run(1)]
    f = followups(runs, {1: [("t.py::gone", "failed")], 3: [], 4: []})
    assert f.after[1] == {"state": "open", "open": ["t.py::gone"], "open_count": 1}
    assert f.still_failing == [{"test": "t.py::gone", "run": 1}]


def test_a_broken_directory_is_settled_by_tests_under_it_but_not_by_a_sibling_with_the_same_prefix():
    runs = [run(3, "ok", scope={"kind": "cli"}), run(2, "ok", scope={"kind": "cli"}), run(1)]
    oc = {1: [("tests/api", "error")], 2: [("tests/api_more.py::x", "passed")], 3: [("tests/api/test_a.py::x", "passed")]}
    assert followups(runs, oc).after[1] == {"state": "fixed", "by": 3}


def test_a_run_that_did_not_finish_is_settled_by_the_same_command_or_a_full_run():
    # 命令行跑出错、超时、取消的存成部分运行（decide_cli_scope：没跑完的不算全量）
    runs = [run(4, "ok", command="pytest a.py", scope={"kind": "cli"}),
            run(3, "error", command="pytest a.py", scope={"kind": "cli"}),
            run(2, "ok", command="pytest -q"), run(1, "timeout", command="pytest -n 4")]
    f = followups(runs, {2: [("a.py::x", "passed")], 4: [("a.py::x", "passed")]})
    assert f.after[3] == {"state": "ran", "by": 4} and f.after[1] == {"state": "ran", "by": 2}
    assert followups([run(1, "cancelled")], {}).after[1] == {"state": "open"}


def test_a_run_that_did_not_finish_is_not_settled_by_a_run_of_another_kind_or_another_line():
    # 平台上只跑一条线时存的命令和全量的一样：比命令之外还要比种类和线
    line_a = {"line": "s1", "line_title": "A", "tests": 3}
    assert followups([run(2, "ok", scope=line_a), run(1, "timeout")], {}).after[1] == {"state": "open"}
    assert followups([run(2, "ok", scope={"line": "s2"}), run(1, "timeout", scope=line_a)], {}).after[1] == {"state": "open"}
    assert followups([run(2, "ok", scope=line_a), run(1, "cancelled", scope=line_a)], {}).after[1] == {"state": "ran", "by": 2}
    assert followups([run(2, "ok"), run(1, "cancelled", scope=line_a)], {}).after[1] == {"state": "ran", "by": 2}


def test_a_full_run_cut_short_by_a_failure_does_not_settle_a_test_it_never_reached():
    # 全量带 -x 时第一个失败就停了：没跑到的测试不在结果里，不能当作删掉了
    runs = [run(3, "ok", tests=2), run(2, tests=1), run(1, command="pytest tests/test_z.py::t", scope={"kind": "cli"})]
    oc = {1: [("tests/test_z.py::t", "failed")], 2: [("tests/test_a.py::x", "failed")],
          3: [("tests/test_a.py::x", "passed"), ("tests/test_b.py::y", "passed")]}
    assert followups(runs[1:], oc).after[1] == {"state": "open", "open": ["tests/test_z.py::t"], "open_count": 1}
    assert followups(runs, oc).after[1] == {"state": "fixed", "by": 3}


def test_old_runs_without_tests_and_empty_test_ids_say_nothing():
    f = followups([run(2, "ok"), run(1)], {1: [("", ""), ("", "failed")], 2: []})
    assert f.after.get(1) is None and f.count == 0


def test_open_tests_and_the_still_failing_list_are_capped():
    many = [(f"t.py::x{i:02d}", "failed") for i in range(60)]
    f = followups([run(1)], {1: many})
    assert f.after[1]["open_count"] == 60 and f.after[1]["open"] == [t for t, _ in many[:20]]
    assert f.count == 60 and len(f.still_failing) == 50 and f.still_failing[0] == {"test": "t.py::x00", "run": 1}


def test_how_many_runs_the_still_failing_tests_are_in_counts_all_of_them_not_only_the_listed():
    runs = [run(3), run(2), run(1)]
    oc = {3: [(f"t.py::a{i:02d}", "failed") for i in range(50)], 2: [("t.py::b", "failed")], 1: [("t.py::c", "failed")]}
    f = followups(runs, oc)
    assert (f.count, len(f.still_failing), {x["run"] for x in f.still_failing}, f.runs) == (52, 50, {3}, 3)


def _new(status: str, tests: list[dict] | None) -> NewRun:
    return NewRun(analysis_id=None, started_at="t0", finished_at="t1", command="pytest -q", status=status,
                  exit_code=0, summary={"tests": len(tests or [])}, tests=tests, paths=None)


def test_followups_are_cached_until_the_runs_change(tmp_path):
    store = Store(tmp_path / "home" / "pystepmap.db")
    pid, _ = store.add_project(name="p", root="/p", config={},
                               analysis=NewAnalysis(engine_version="0.1.0", summary={}, graph_json='{"schema_version": 1}'))
    store.add_run(pid, _new("tests_failed", [{"test": "t.py::a", "outcome": "failed"}]))
    first = followups_for(store, pid, store.list_runs(pid))
    assert followups_for(store, pid, store.list_runs(pid)) is first and first.count == 1
    store.add_run(pid, _new("ok", [{"test": "t.py::a", "outcome": "passed"}]))
    again = followups_for(store, pid, store.list_runs(pid))
    assert again is not first and again.count == 0
