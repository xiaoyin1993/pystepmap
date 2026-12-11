"""命令行的 pystepmap test：在调用的人的终端里跑测试命令，挂上记录插件，把这次运行存进平台的库，最后几行说这次走到了
哪些功能线、还缺什么（流程是 testflows.run_cli_tests，这里是它外面的胶水）。

- 用法：pystepmap test [--project <名字或 id>] -- <命令…>。`--` 之后只有一个参数时原样交给 /bin/sh -c（要 &&、要设
  PYTHONPATH=src:$PYTHONPATH 时整条用单引号括起来）；多个参数时每段按 shell 的写法加引号再拼（shlex.join）。命令在
  当前目录执行。项目：给了 --project 用它（id、名字）；否则用当前目录所在的、平台上已添加的项目。
- 输出和退出码跟直接跑一样（输出由 runner 原样转给终端）；pystepmap 自己加的行都写在测试输出之后、不超过 MAX_LINES 行。
- pystepmap 自己出任何问题（不在项目里、项目正忙、命令挡住了插件、分析或准备失败、自己的异常）都照样把命令跑完，只少
  了记录、多一行"pystepmap：……，这次没有记录"。记录插件导入失败（pytest 以退出码 4 退出、一个测试都没跑）时不带它
  重跑一遍。
- 流程在一个线程里跑，主线程等它：等的时候 Ctrl+C（SIGINT）只置位 cancel（runner 中断整个进程组，测试进程在自己的
  会话里、收不到终端的 Ctrl+C），等流程存下"取消"的运行、放掉锁，返回 130。

不导入平台的接口；MCP 进程不导入这里（它会带进 runner）。这里不是流程代码，不加 pystepkit 标记。
"""

from __future__ import annotations

import os
import shlex
import signal
import subprocess
import sys
import threading
from pathlib import Path
from typing import BinaryIO

from .store import DB_NAME, Store, default_home

USAGE = ("用法：pystepmap test [--project <名字或 id>] -- <测试命令…>\n"
         "  例：pystepmap test -- uv run pytest tests -q\n"
         "  要 && 或设 PYTHONPATH 时整条用单引号括起来：pystepmap test -- 'PYTHONPATH=src:$PYTHONPATH pytest -q'")
NOT_IN_PROJECT = "这个目录不在平台的项目里（用 MCP 的 analyze_project 添加）"
BUSY = "平台或 MCP 正在分析或跑这个项目的测试"
BUSY_CLI = "另一个终端正在用 pystepmap test 跑这个项目的测试"
HIDES_PLUGIN = ("命令里给 PYTHONPATH 赋了值、没接上原来的，挡住了记录插件；要记录就写成 "
                "pystepmap test -- 'PYTHONPATH=src:$PYTHONPATH …'")
PLUGIN_IMPORT = "记录插件没挂上（被测项目的 Python 低于 3.12？），不带它重跑一遍"
MAX_LINES = 6  # pystepmap 自己加的行最多几行（汇总）
MAX_LINE_ROWS = 5  # 汇总里最多列几条这次走到的线


def command_of(args: list[str]) -> str:
    """一个参数原样当命令；多个参数按 shell 的写法加引号再拼。"""
    return args[0] if len(args) == 1 else shlex.join(args)


def _parse(argv: list[str]) -> tuple[str | None, list[str]]:
    """(--project 的值, 命令的各段)。没写 -- 时第一个不认识的参数起都算命令。"""
    project, rest = None, list(argv)
    while rest:
        head = rest[0]
        if head == "--":
            return project, rest[1:]
        if head == "--project" and len(rest) > 1:
            project, rest = rest[1], rest[2:]
        elif head.startswith("--project="):
            project, rest = head.split("=", 1)[1], rest[1:]
        else:
            break
    return project, rest


def _say(text: str) -> None:
    print(f"pystepmap：{text}", flush=True)


def _exit_code(code: int | None) -> int:
    """命令的退出码给 sys.exit 用：被信号结束的（负数）按 shell 的习惯写成 128 + 信号；没有退出码时 1。"""
    if code is None:
        return 1
    return 128 - code if code < 0 else code


def _run_plain(command: str, cwd: str, reason: str) -> int:
    """不记录地照跑：继承标准输入输出，跑完再说一行为什么没记录（单写 | tail 时也看得到），返回命令的退出码；被 Ctrl+C
    中断过时 130。Ctrl+C 时终端把中断发给了整个前台进程组，命令自己也收到了：等它收完尾自己退出（pytest 要跑 fixture
    的 teardown），不像 subprocess.call 那样 0.25 秒后杀掉它。"""
    try:
        proc = subprocess.Popen(["/bin/sh", "-c", command], cwd=cwd)
    except OSError as e:
        _say(f"命令没能启动：{getattr(e, 'strerror', None) or e}")
        return 127
    interrupted = False
    while True:
        try:
            code = proc.wait()
            break
        except KeyboardInterrupt:
            interrupted = True
    _say(f"{reason}，这次没有记录")
    return 130 if interrupted else _exit_code(code)


def _find_project(store: Store, ref: str | None, cwd: str) -> tuple[dict | None, str]:
    """(项目, 找不到时的原因)：给了 ref 按 id、名字（唯一）找；没给按当前目录找（shared.containing_project）。"""
    from .shared import containing_project

    projects = store.list_projects()
    if ref is None:
        return containing_project(projects, Path(cwd).resolve()), NOT_IN_PROJECT
    found = next((p for p in projects if p["id"] == ref), None)
    named = [p for p in projects if p["name"] == ref]
    if found is None and len(named) == 1:
        found = named[0]
    return found, f"平台上没有项目「{ref}」" if not named else f"平台上有几个项目都叫「{ref}」，用 id 指定"


class _Echo:
    """转给终端的输出：记下写过没有（流程出了意外时据此判断命令跑过没有，跑过的不再照跑一遍）。"""

    def __init__(self, raw: BinaryIO):
        self.raw, self.wrote = raw, False

    def write(self, data: bytes) -> int:
        self.wrote = True
        return self.raw.write(data)

    def flush(self) -> None:
        self.raw.flush()


def main(argv: list[str]) -> int:
    """argv 是 test 之后的参数。返回退出码：命令的；用法不对 2；被 Ctrl+C 中断 130。"""
    ref, args = _parse(argv)
    if not args:
        print(USAGE, file=sys.stderr)
        return 2
    command, cwd = command_of(args), os.getcwd()
    try:
        home = default_home()
        if not (home / DB_NAME).exists():  # 没用过平台：不为它建库
            return _run_plain(command, cwd, NOT_IN_PROJECT)
        store = Store(home / DB_NAME)
        project, why = _find_project(store, ref, cwd)
    except Exception as e:  # noqa: BLE001 —— pystepmap 自己的任何问题：照跑
        return _run_plain(command, cwd, f"pystepmap 出错了（{type(e).__name__}）")
    if project is None:
        return _run_plain(command, cwd, why)
    return _record(store, home, project, command, cwd)


def _record(store: Store, home: Path, project: dict, command: str, cwd: str) -> int:
    """在线程里跑 run_cli_tests，主线程等（Ctrl+C 置位 cancel 接着等），按结果打汇总或照跑。"""
    from .locks import clear_holder, holder
    from .testflows import run_cli_tests

    cancel = threading.Event()
    echo = _Echo(sys.stdout.buffer)
    box: dict = {}

    def work() -> None:
        try:
            box["result"] = run_cli_tests(store, project["id"], command, cwd, cancel=cancel, echo=echo)
        except BaseException as e:  # noqa: BLE001 —— 线程里的异常交给主线程说
            box["error"] = e

    interrupted = threading.Event()

    def on_sigint(_signum: int, _frame: object) -> None:  # Ctrl+C：只置位，不抛 KeyboardInterrupt（打断 join 会弄乱线程的状态）
        interrupted.set()
        cancel.set()

    sys.stdout.flush()
    worker = threading.Thread(target=work, name="pystepmap-test", daemon=True)
    try:
        previous = signal.signal(signal.SIGINT, on_sigint)
    except ValueError:  # 不在主线程里（只有测试会这样调）：照旧靠 KeyboardInterrupt
        previous = None
    worker.start()
    try:
        while worker.is_alive():
            try:
                worker.join(0.2)
            except KeyboardInterrupt:
                on_sigint(signal.SIGINT, None)
    finally:
        if previous is not None:
            signal.signal(signal.SIGINT, previous)
    if "error" in box:
        clear_holder(home, project["id"])  # 流程半路出去时留的话可能还在
        if interrupted.is_set():
            return 130
        if echo.wrote:
            _say(f"测试跑完了，但没记下来（pystepmap 出错了：{type(box['error']).__name__}）")
            return 1
        return _run_plain(command, cwd, f"pystepmap 出错了（{type(box['error']).__name__}）")
    result = box["result"]
    if result["kind"] == "ok":
        try:
            lines = summary_lines(store, project, result["run_id"])
        except Exception as e:  # noqa: BLE001 —— 汇总只是锦上添花：出错只说一句
            lines = [f"pystepmap：记下运行 #{result['run_id']}（汇总出错：{type(e).__name__}）"]
        print("\n".join(lines), flush=True)
        return 130 if interrupted.is_set() else _exit_code(result["exit_code"])
    if interrupted.is_set():
        return 130
    code = result.get("code")
    if code == "plugin_import":
        again = "；命令里 && 前面的部分会再跑一次" if "&&" in command or ";" in command else ""
        return _run_plain(command, cwd, PLUGIN_IMPORT + again)
    if "exit_code" in result:  # 命令跑完了，存的时候出错
        _say(f"测试跑完了，但没记下来（{result['reason']}）")
        return _exit_code(result["exit_code"])
    if code == "busy":
        return _run_plain(command, cwd, BUSY_CLI if holder(home, project["id"]) == "cli_tests" else BUSY)
    return _run_plain(command, cwd, {"hides_plugin": HIDES_PLUGIN}.get(code, result["reason"]))


def summary_lines(store: Store, project: dict, run_id: int) -> list[str]:
    """跑完之后的汇总（不超过 MAX_LINES 行）：

    pystepmap：记下运行 #31（12 个用例，全部通过），走到 3 条功能线：
      账户转账 — 还有 2 个结局没有测试走到
      算手续费 — 结局都走到了
    另有 4 条功能线没有任何测试走过，2 条改过之后没再跑过测试（MCP 的 list_flows 里有标记）

    全量的写"记下全量运行"。走到的线按合起来看还没走到的结局个数从多到少；最后一行按合起来看，两个数都是 0 时不写。
    核对不一致时加一行。没有路径的运行（取消、没收到记录、Python 版本不够）只写一行：结果（没收到记录的写"没有记下
    走过的路径"，不写"出错"：测试本身可能是通过的）和说明的第一句。"""
    from pystepmap.model import from_json

    from .merged import merged_view, stored_uncovered

    pid = project["id"]
    run = store.run_info(pid, run_id)
    s = run["summary"]
    head = f"pystepmap：记下{'全量' if run.get('scope') is None else ''}运行 #{run_id}（{_result_text(run)}）"
    if run["paths_size"] is None:
        note = (s.get("note") or "").split("。", 1)[0]
        if run["status"] == "error":  # 命令跑完了、只是没记下路径（Python 版本不够、没收到记录）：测试本身不一定出错
            head = f"pystepmap：运行 #{run_id} 没有记下走过的路径"
        return [head + (f"：{note}" if note else "")]
    latest = store.latest_analysis(pid)
    text = None if latest is None else store.graph_json(latest["id"])
    view = None
    if text is not None:
        graph = from_json(text)
        view = merged_view(store, pid, latest["id"], graph, Path(project["root"]),
                           stored_uncovered(store, pid, latest["id"], graph))
    if view is None:
        return [head]
    titles = {(ln.sid or ln.id): ln.title_full or ln.title for ln in graph.lines}
    for sid, o in store.get_overrides(pid).items():
        if o.get("title") and sid in titles:
            titles[sid] = o["title"]
    walked = view.lines_walked_by(run_id)
    states = view.states() if walked else {}
    marks = view.marks()
    none = sum(1 for m in marks.values() if m == "none")
    stale = sum(1 for m in marks.values() if m == "stale")
    tail = [part for part in (f"{none} 条功能线没有任何测试走过" if none else "",
                              f"{stale} 条改过之后没再跑过测试" if stale else "") if part]
    verify = s.get("verify") or {}
    extra = []
    if verify.get("ok") is False:
        extra.append(f"图和实际执行不一致：{verify.get('mismatches')}（在平台上看详情；多半是图过期了，先 analyze_project）。")
    if tail:
        extra.append(f"另有 {'，'.join(tail)}（MCP 的 list_flows 里有标记）")
    if not walked:
        return [head, *extra]
    rows = sorted(walked, key=lambda sid: -states[sid].missed)  # 稳定排序：个数一样时按图里的顺序
    room = min(MAX_LINE_ROWS, MAX_LINES - 1 - len(extra))
    shown = rows if len(rows) <= room else rows[:room - 1]
    out = [f"{head}，走到 {len(walked)} 条功能线："]
    for sid in shown:
        missed = states[sid].missed
        out.append(f"  {titles.get(sid, sid)} — " + (f"还有 {missed} 个结局没有测试走到" if missed else "结局都走到了"))
    if len(shown) < len(rows):
        out.append(f"  另有 {len(rows) - len(shown)} 条")
    return out + extra


def _result_text(run: dict) -> str:
    """一次运行的结果（措辞同界面的 runResultText，前面多写用例数）。"""
    s, status = run["summary"], run["status"]
    if status == "cancelled":
        return "已取消"
    if status == "timeout":
        return "超时，测试没有跑完"
    tests = s.get("tests", 0)
    parts = [f"{s.get('passed', 0)} 通过"]
    parts += [f"{s[k]} {word}" for k, word in (("failed", "失败"), ("skipped", "跳过"), ("errors", "出错")) if s.get(k)]
    if status == "error":
        code = run.get("exit_code")
        why = "出错" if code is None else f"出错（退出码 {code}）"
        return f"{tests} 个用例，{'、'.join(parts)}，{why}" if tests else why
    if not tests:
        return "没有收集到测试"
    if len(parts) == 1 and s.get("passed", 0) == tests:
        return f"{tests} 个用例，全部通过"
    return f"{tests} 个用例，{'、'.join(parts)}"
