"""命令行的 pystepmap test（clitests 和 testflows.run_cli_tests）：在当前终端跑测试命令，挂上记录插件，存进平台的库；
pystepmap 自己出任何问题都照样把命令跑完，只少了记录、多一行说明。"""

from __future__ import annotations

import os
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from pystepmap_server import runner
from pystepmap_server.clitests import command_of, main
from pystepmap_server.flows import add_project
from pystepmap_server.locks import (
    clear_holder,
    holder,
    try_lock_project,
    unlock_project,
    write_holder,
)
from pystepmap_server.store import Store
from test_merged import EXTRA, EXTRA_TEST

TRANSFER = Path(__file__).resolve().parents[2] / "examples" / "transfer"
PY = shlex.quote(sys.executable)
ALL = f"{PY} -m pytest -q"  # 没配 testpaths：不给路径才不算缩小范围
EXTRA_ONLY = f"{PY} -m pytest tests/test_extra.py -q"


@pytest.fixture
def home(tmp_path, monkeypatch) -> Path:
    h = tmp_path / "pystepmap-home"
    monkeypatch.setenv("PYSTEPMAP_HOME", str(h))
    return h


@pytest.fixture
def store(home) -> Store:
    return Store(home / "pystepmap.db")


@pytest.fixture
def project(tmp_path, store, monkeypatch) -> tuple[Path, str]:
    """转账示例的副本加"算手续费"那条线（tests/test_extra.py 只测"手续费正常"），加进平台，当前目录设成它。"""
    root = tmp_path / "work" / "two"
    shutil.copytree(TRANSFER, root, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
    (root / "extra.py").write_text(EXTRA, encoding="utf-8")
    (root / "tests" / "test_extra.py").write_text(EXTRA_TEST, encoding="utf-8")
    pid = add_project(store, str(root), None, None)["project_id"]
    monkeypatch.chdir(root)
    return root, pid


def ours(out: str) -> list[str]:
    """pystepmap 自己加的行：以"pystepmap："开头的、汇总里缩进的、最后一行。"""
    return [line for line in out.splitlines()
            if line.startswith(("pystepmap：", "  ")) or "MCP 的 list_flows 里有标记" in line]


def break_extra_test(root: Path) -> None:
    p = root / "tests" / "test_extra.py"
    p.write_text(EXTRA_TEST.replace('== "手续费正常"', '== "不对"'), encoding="utf-8")


def test_a_full_cli_run_is_recorded_as_full(project, store, capfd):
    _root, pid = project
    code = main(["--", ALL])
    out = capfd.readouterr().out
    assert code == 0 and "10 passed" in out
    assert "pystepmap：记下全量运行 #" in out and "（10 个用例，全部通过），走到 2 条功能线：" in out
    assert "  算手续费 — 还有 1 个结局没有测试走到" in out
    run = store.latest_full_run(pid)
    assert run["summary"]["via"] == "cli" and run["scope"] is None and run["command"] == ALL
    assert 2 <= len(ours(out)) <= 6
    assert "没有任何测试走过" not in out  # 每条线都走过：最后一行不写


def test_one_file_is_a_partial_run(project, store, capfd):
    _root, pid = project
    code = main(["--", sys.executable, "-m", "pytest", "tests/test_extra.py", "-q"])  # 多个参数：按 shell 的写法拼
    out = capfd.readouterr().out
    assert code == 0 and "1 passed" in out
    [run] = store.list_runs(pid)
    assert run["scope"] == {"kind": "cli"} and run["summary"]["via"] == "cli"
    assert "pystepmap：记下运行 #" in out and "走到 1 条功能线" in out
    assert "  算手续费 — 还有 1 个结局没有测试走到" in out
    assert "另有 1 条功能线没有任何测试走过（MCP 的 list_flows 里有标记）" in out


def test_failing_tests_keep_their_exit_code(project, store, capfd):
    root, pid = project
    break_extra_test(root)
    code = main(["--", ALL])
    out = capfd.readouterr().out
    assert code == 1 and "1 failed" in out
    assert store.list_runs(pid)[0]["status"] == "tests_failed"
    assert "1 失败" in next(line for line in out.splitlines() if line.startswith("pystepmap："))


def test_last_failed_reruns_only_the_failures(project, store, capfd):
    """--lf 真的只跑上次失败的（命令行不关 pytest 的缓存），记成部分运行；之前那次全跑的照样是全量。"""
    root, pid = project
    break_extra_test(root)
    assert main(["--", ALL]) == 1
    capfd.readouterr()
    code = main(["--", f"{ALL} --lf"])
    out = capfd.readouterr().out
    tests_part = out.split("pystepmap：")[0]
    assert code == 1 and "1 failed" in tests_part and " passed" not in tests_part
    latest, first = store.list_runs(pid)
    assert latest["scope"] == {"kind": "cli"} and first["scope"] is None


def test_stop_on_first_failure_is_partial(project, store, capfd):
    root, pid = project
    break_extra_test(root)
    assert main(["--", f"{ALL} -x"]) == 1
    assert store.list_runs(pid)[0]["scope"] == {"kind": "cli"}


@pytest.mark.parametrize("extra", ["--co", "--setup-plan", "--ignore=tests/test_extra.py", "-vk 'not zzz'"])
def test_runs_that_are_not_the_whole_suite_do_not_replace_the_full_run(project, store, capfd, extra):
    """只收集、只排 fixture、--ignore 掉一部分、连写的 -k：记成部分运行，合起来看的底还是之前那次全量。"""
    _root, pid = project
    assert main(["--", ALL]) == 0
    full = store.latest_full_run(pid)["id"]
    main(["--", f"{ALL} {extra}"])
    capfd.readouterr()
    assert store.list_runs(pid)[0]["scope"] == {"kind": "cli"}
    assert store.latest_full_run(pid)["id"] == full


@pytest.mark.skipif(sys.prefix == sys.base_prefix, reason="测试不在虚拟环境里跑：没有可能被去掉的")
def test_the_callers_virtualenv_is_passed_on_as_is(project, monkeypatch, capfd):
    """命令行只加记录插件、不动别的环境：pystepmap 装在调用的人自己的虚拟环境里（在被测项目外面也一样）时，VIRTUAL_ENV、
    PATH 里它的 bin 原样传下去（平台服务才要去掉自己的虚拟环境）。"""
    own_bin = os.path.join(sys.prefix, "bin")
    monkeypatch.setenv("VIRTUAL_ENV", sys.prefix)
    monkeypatch.setenv("PATH", os.pathsep.join([own_bin, "/usr/bin", "/bin"]))
    main(["--", 'echo "VE=$VIRTUAL_ENV"; echo "P=$PATH"'])
    out = capfd.readouterr().out
    assert f"VE={sys.prefix}\n" in out and f"P={own_bin}{os.pathsep}" in out


def test_unknown_directory_runs_without_recording(tmp_path, home, monkeypatch, capfd):
    d = tmp_path / "elsewhere"
    (d / "tests").mkdir(parents=True)
    (d / "tests" / "test_a.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
    monkeypatch.chdir(d)
    code = main(["--", ALL])
    out = capfd.readouterr().out
    assert code == 0 and "1 passed" in out
    assert ours(out) == ["pystepmap：这个目录不在平台的项目里（用 MCP 的 analyze_project 添加），这次没有记录"]


def test_unknown_project_option_runs_without_recording(project, store, capfd):
    _root, pid = project
    assert main(["--project", "没有这个", "--", EXTRA_ONLY]) == 0
    out = capfd.readouterr().out
    assert "1 passed" in out and ours(out) == ["pystepmap：平台上没有项目「没有这个」，这次没有记录"]
    assert main(["--project", pid, "--", EXTRA_ONLY]) == 0
    assert len(store.list_runs(pid)) == 1


def test_busy_project_runs_without_recording(project, store, home, capfd):
    """平台或 MCP 正拿着项目的锁：不等，照跑、不记录、一行说明，退出码照旧。"""
    _root, pid = project
    fd = try_lock_project(home, pid)
    try:
        code = main(["--", EXTRA_ONLY])
    finally:
        unlock_project(fd)
    out = capfd.readouterr().out
    assert code == 0 and "1 passed" in out
    assert ours(out) == ["pystepmap：平台或 MCP 正在分析或跑这个项目的测试，这次没有记录"]
    assert store.list_runs(pid) == []


def test_project_held_by_another_terminal_says_so(project, store, home, capfd):
    """拿着锁的是另一个终端里的 pystepmap test（留了话、进程还在）：说是另一个终端在跑，不说"平台或 MCP"。"""
    _root, pid = project
    fd = try_lock_project(home, pid)
    write_holder(home, pid, "cli_tests")
    try:
        code = main(["--", EXTRA_ONLY])
    finally:
        clear_holder(home, pid)
        unlock_project(fd)
    out = capfd.readouterr().out
    assert code == 0 and "1 passed" in out
    assert ours(out) == ["pystepmap：另一个终端正在用 pystepmap test 跑这个项目的测试，这次没有记录"]
    assert store.list_runs(pid) == []


def test_ctrl_c_while_running_plainly_waits_for_the_command_to_clean_up(tmp_path):
    """不记录地照跑（这里是没用过平台）时 Ctrl+C：终端把中断发给整个前台进程组，命令自己也收到了；等它收完尾自己退出
    （pytest 要跑 fixture 的 teardown），不在 0.25 秒后杀掉它。退出码 130，照样说一行为什么没记录。"""
    ready, cleaned = tmp_path / "ready", tmp_path / "cleaned"
    child = ("import pathlib, signal, sys, time\n"
             "hit = []\n"
             "signal.signal(signal.SIGINT, lambda *_: hit.append(1))\n"
             f"pathlib.Path({str(ready)!r}).write_text('')\n"
             "while not hit:\n"
             "    time.sleep(0.05)\n"
             "time.sleep(1.5)\n"
             f"pathlib.Path({str(cleaned)!r}).write_text('')\n"
             "sys.exit(2)\n")
    code = ("import sys\n"
            "from pystepmap_server.clitests import main\n"
            f"sys.exit(main(['--', {sys.executable!r}, '-c', {child!r}]))\n")
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYSTEPMAP_", "PYTEST_"))}
    env["PYSTEPMAP_HOME"] = str(tmp_path / "home")  # 没有库：照跑
    proc = subprocess.Popen([sys.executable, "-c", code], cwd=tmp_path, env=env, stdin=subprocess.DEVNULL,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    try:
        deadline = time.monotonic() + 30
        while not ready.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert ready.exists()
        os.killpg(proc.pid, signal.SIGINT)  # 像终端里的 Ctrl+C：整个进程组都收到
        out, _ = proc.communicate(timeout=30)
    finally:
        if proc.poll() is None:
            os.killpg(proc.pid, signal.SIGKILL)
            proc.wait()
    assert cleaned.exists(), out
    assert proc.returncode == 130
    assert "pystepmap：这个目录不在平台的项目里" in out and "这次没有记录" in out


def test_pythonpath_override_runs_without_recording(project, store, capfd):
    _root, pid = project
    code = main(["--", f"PYTHONPATH=. {EXTRA_ONLY}"])
    out = capfd.readouterr().out
    assert code == 0 and "1 passed" in out
    [line] = ours(out)
    assert "命令里给 PYTHONPATH 赋了值、没接上原来的，挡住了记录插件" in line and "'PYTHONPATH=src:$PYTHONPATH" in line
    assert line.endswith("，这次没有记录") and store.list_runs(pid) == []


def test_old_python_still_runs_the_tests(project, store, capfd):
    """被测项目的 Python 没有 sys.monitoring（低于 3.12）：测试照常跑完、退出码不变，只多一行说明（不说"出错"）；
    运行照存（没有路径，记成部分运行）。"""
    _root, pid = project
    script = "import sys; del sys.monitoring; import pytest; sys.exit(pytest.main(['tests/test_extra.py', '-q']))"
    code = main(["--", sys.executable, "-c", script])
    out = capfd.readouterr().out
    assert code == 0 and "1 passed" in out
    [line] = ours(out)
    assert line.startswith("pystepmap：运行 #") and "没有记下走过的路径：" in line and "低于 3.12，记录插件记不了" in line
    assert "出错" not in line  # 测试本身是通过的
    [run] = store.list_runs(pid)
    assert run["status"] == "error" and "低于 3.12，记录插件记不了" in run["summary"]["note"]
    assert run["scope"] == {"kind": "cli"}  # 没有路径：不算全量（不占全量的名额）


def test_plugin_import_failure_reruns_without_it(project, store, capfd, monkeypatch, tmp_path):
    """记录插件导入失败（pytest 以退出码 4 退出、一个测试都没跑）：不带插件重跑一遍，不记录；命令里有 && 时说前面会再跑一次。"""
    _root, pid = project
    empty = tmp_path / "no-plugin"
    empty.mkdir()
    monkeypatch.setattr(runner, "write_plugin_dir", lambda home: empty)
    code = main(["--", EXTRA_ONLY])
    out = capfd.readouterr().out
    assert code == 0 and "1 passed" in out
    assert ours(out) == ["pystepmap：记录插件没挂上（被测项目的 Python 低于 3.12？），不带它重跑一遍，这次没有记录"]
    assert main(["--", f"true && {EXTRA_ONLY}"]) == 0
    assert "；命令里 && 前面的部分会再跑一次" in capfd.readouterr().out
    assert store.list_runs(pid) == []


def test_ctrl_c_stops_the_group_and_releases_the_lock(project, store, home):
    """跑着的时候 Ctrl+C：测试进程组被中断，存一条"取消"的运行，放掉项目的锁，退出码 130。"""
    root, pid = project
    (root / "tests" / "test_slow.py").write_text("import time\n\n\ndef test_slow():\n    time.sleep(30)\n",
                                                 encoding="utf-8")
    main_thread = threading.get_ident()

    def interrupt() -> None:
        deadline = time.monotonic() + 20
        while holder(home, pid) != "cli_tests" and time.monotonic() < deadline:
            time.sleep(0.05)
        time.sleep(1.0)
        signal.pthread_kill(main_thread, signal.SIGINT)

    threading.Thread(target=interrupt, daemon=True).start()
    started = time.monotonic()
    code = main(["--", f"{PY} -m pytest tests/test_slow.py -q"])
    assert code == 130 and time.monotonic() - started < 20
    fd = try_lock_project(home, pid)
    assert fd is not None
    unlock_project(fd)
    assert holder(home, pid) is None
    assert store.list_runs(pid)[0]["status"] == "cancelled"


def test_holder_is_written_while_running_and_cleared_after(project, home, capfd):
    """跑着的时候项目锁旁边留着"命令行在跑测试"的话（平台据此说是谁在忙），跑完删掉。"""
    root, pid = project
    holder_file = home / "locks" / f"{pid}.holder"
    (root / "tests" / "test_peek.py").write_text(
        "import json\nimport pathlib\n\n\ndef test_peek():\n"
        f"    assert json.loads(pathlib.Path({str(holder_file)!r}).read_text())['what'] == 'cli_tests'\n",
        encoding="utf-8")
    assert main(["--", f"{PY} -m pytest tests/test_peek.py -q"]) == 0, capfd.readouterr().out
    assert not holder_file.exists() and holder(home, pid) is None


def test_the_test_subcommand(project, store, capfd):
    from pystepmap.cli import main as cli_main

    _root, pid = project
    assert cli_main(["test", "--", EXTRA_ONLY]) == 0
    assert "1 passed" in capfd.readouterr().out and len(store.list_runs(pid)) == 1


def test_command_of():
    assert command_of(["a b && c"]) == "a b && c"
    assert command_of(["uv", "run", "pytest", "tests/x y.py"]) == "uv run pytest 'tests/x y.py'"


def test_usage_without_a_command(capsys):
    assert main([]) == 2
    assert main(["--"]) == 2
    assert "pystepmap test" in capsys.readouterr().err
