# AI 的测试进平台 + 降噪省 token：实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新命令 `pystepmap test` 让 AI 照常跑的测试也记进平台；平台和 MCP 按"合起来看"标出没有测试走过、改过之后没再跑过的功能线；
运行测试时看得到剩余时间；顺带去掉几处噪音和重复输出。

**Architecture:** 命令行复用平台跑测试的那串步骤（`testflows`），另写一条流程 `run_cli_tests`，在调用者的终端里跑命令、实时透传输出、
存库。"合起来看"放在新模块 `merged.py`：以最近一次全量运行为底，并上之后的部分运行，平台接口、MCP、命令行的汇总都用它。前端加
剩余时间的估算和侧栏标记。降噪的几处是互不相干的小改动，先做。

**Tech Stack:** Python 3.12（core / server，pytest），pystepkit 标记的流程代码（flow-style），SQLite，Vue 3 + TypeScript（vitest）。

**Spec:** `docs/superpowers/specs/2026-12-10-test-runs-cli-design.md`、`docs/superpowers/specs/2026-12-10-noise-and-tokens-design.md`

## Global Constraints

- 直接在 main 上改；**不提交、不推**——主人开口才提交（每个任务末尾只跑检查，不 commit）。
- 跑命令前 `export PATH=/opt/homebrew/bin:$PATH`；前端 `export PATH="$HOME/.local/share/mise/installs/node/22/bin:$PATH"`，在 `web/` 下 `npx vitest run`、`npm run build`。
- 全量 `uv run pytest -q` 约 2 分钟，放后台跑；平时只跑相关文件。`uv run ruff check .` 必须全过。
- `testflows.py`、`flows.py` 里的编排代码按 `.claude/skills/flow-style/SKILL.md` 写：编排函数只写走向，干活放进 `@step`，判断放进 `@condition`；改完 `uv run pystepmap check . --files <改过的文件>` 通过。`@step` / `@condition` 的 title 写字面量。
- `pystepmap mcp` 的进程和分析子进程不导入 `testflows`、`runner`、`clitests`（`server/tests/test_flows.py::test_pystepmap_mcp_and_the_analysis_worker_never_load_the_test_runner` 查 `sys.modules`）。`merged.py` 不导入它们。
- 不改数据库结构版本（仍是 6）：命令行的范围写进 `scope_json`（`{"kind": "cli"}`），"谁跑的"和线的指纹写进 `summary_json`。
- 用户看得到的中文措辞照两份 spec 原文；pystepmap 在命令行里自己加的输出每行以 `pystepmap：` 开头，汇总不超过 6 行。
- 不碰用户的平台数据：手工试用时 `PYSTEPMAP_HOME=<临时目录>`；**不要在用户的真实项目里跑 `pystepmap test`**（会跑它的测试）。

## Review Focus

1. 被测项目的 Python 低于 3.12 时用 `pystepmap test`：测试照常跑完、退出码不变，只多一行说明（Task 5、Task 10 各有测试）。
2. `--lf`、`-x` 中途停下、只给一个测试文件：记成部分运行，不记成全量；`--lf` 真的只跑上次失败的（缓存没被关掉）（Task 5、Task 10）。
3. 命令行跑着时按 Ctrl+C：测试进程组被中断、项目锁放掉、退出码 130、存一条"取消"的运行（Task 10）。
4. 平台正在跑全部测试时用 `pystepmap test`：照跑、不记录、一行说明，退出码不变；反过来命令行拿着锁时平台点运行得到"正在忙"，界面写"命令行正在跑这个项目的测试"（Task 10、Task 12）。
5. 部分运行之后代码改了（函数多了 / 少了结局）：合起来看不把已经不存在的节点算走到；这条线标"改过之后没再跑过"（Task 8）。

---

## 第一部分：降噪、省 token（spec 二）

### Task 1: `while True` 后面不补"执行到函数末尾"

**Files:**
- Modify: `core/src/pystepmap/build.py`（`_emit_loop` 约 792–805 行；`_redirect` 的说明约 391 行）
- Modify: `docs/graph-schema.md`（loop_exit 的说明）
- Test: `core/tests/test_build_control.py`（改 `test_while_true_poll_loop_is_drawn_when_header_has_call` 的 spin 部分，加新测试）、`core/tests/test_outline.py`、`web/src/graph/layout.test.ts`

**Interfaces:**
- Produces: `_always_true(test: ast.expr) -> bool`（`build.py` 模块级）：`ast.Constant` 且 `bool(value)` 为真时 True；不做常量传播。

- [ ] **Step 1: 改旧测试、写新测试**

`test_while_true_poll_loop_is_drawn_when_header_has_call` 里 spin 那段改成：
```python
s = fg_of(tmp_path, src, "spin")
loop, work_n = node_by(s, type="loop"), node_by(s, type="step")
assert [n.title for n in s.nodes if n.type == "end"] == ["未捕获异常退出"]  # 没有"执行到函数末尾"
assert {(loop.id, work_n.id, "loop_each"), (work_n.id, loop.id, "loop_back")} <= _edges(s)
assert not [e for e in s.edges if e.kind == "loop_exit"]
```
新测试 `test_while_true_leaves_only_through_break`：
```python
src = '''
def work(): ...
def stop(): ...
def wf():
    while True:
        if stop():
            break
        work()
    else:
        work()
    return 1
def ones():
    while 1:
        work()
'''
g = fg_of(tmp_path, src, "wf")
assert not [e for e in g.edges if e.kind == "loop_exit"]
assert len([n for n in g.nodes if n.type == "step"]) == 2  # else 体里的 work() 走不到、不画
ret = node_by(g, line=11)
assert ret.id in _reachable_ids(g)  # 经 break 走到 return 1（_reachable_ids 用测试文件里已有的可达性辅助，没有就照 selfcheck._reachable 写一个）
o = fg_of(tmp_path, src, "ones")
assert "执行到函数末尾" not in [n.title for n in o.nodes]
```
再加一条自检不报的断言：对 spin 跑 `run_selfcheck({s.key: s}, [])`，`dead_ends == []`、`unreachable == []`。

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest core/tests/test_build_control.py -q -k "while_true"`
Expected: FAIL（现在有 loop_exit 和"执行到函数末尾"）

- [ ] **Step 3: 实现**

`_emit_loop`：`isinstance(st, ast.While) and _always_true(st.test)` 时不 `_emit(lp.orelse, [_Out(nid, "loop_exit")])`，只返回 `ctx.breaks`。改 `_redirect` 说明里"每个循环节点都要有自己的 loop_exit"为"恒为真的 while 没有"。`docs/graph-schema.md` 里 loop_exit 那条加同样一句。

- [ ] **Step 4: 看下游是否都接受"循环没有 loop_exit"**

`grep -rn loop_exit core/src server/src web/src --include=*.py --include=*.ts`，逐个看 `outline.py`、`diff.py`、`requirements.py`、`mcp_tools.py`、`web/src/graph/layout.ts`、`viewmodel.ts`、`diffview.ts` 有没有假定每个循环都有 loop_exit。为每处假定的加一个测试：`core/tests/test_outline.py` 加 `test_outline_of_an_endless_loop`（spin 的大纲能出、不报错，没有"循环结束后"那一段）；`web/src/graph/layout.test.ts` 加一个循环节点只有 `loop_each` / `loop_back` 的小图，断言布局不抛错、每个节点都有坐标。假定不成立的地方改掉。

- [ ] **Step 5: 跑测试**

Run: `uv run pytest core/tests -q`（约 20 秒）；`cd web && npx vitest run src/graph`
Expected: 全过

### Task 2: `get_requirement` 对得上时只给一两行

**Files:**
- Modify: `server/src/pystepmap_server/mcp_tools.py`（`_requirement_text` 1533 行起、`_outcome_coverage` 1603 行起、`_picture`）
- Modify: `docs/claude-code.md`（get_requirement 那一行）
- Test: `server/tests/test_mcp_tools.py`

**Interfaces:**
- Produces: `_outcome_coverage(v, cmp) -> tuple[bool | None, list[str]]` 语义改为：返回的行**只含**没走到 / 说不准 / 实现里还没有的结局（走到的不列）；第一项不变。Task 9 会把它的数据源换成合起来看。
- Produces: `_picture_line(v, r) -> str`：平台开着时 `图：http://127.0.0.1:<port>/#/…`，没开时空串（短格式用）；`_picture` 不变（长格式用）。

- [ ] **Step 1: 写测试**

在 `test_mcp_tools.py` 现有的需求测试夹具上（找一个"对得上"的需求，没有就照现有写法新建）：
```python
def test_a_matching_requirement_is_one_or_two_lines(...):
    text = tools.call("get_requirement", {"requirement": rid})
    body = [l for l in text.splitlines() if l.strip()]
    assert body[0].startswith(f"需求 {rid}「") and "设计和实现对得上" in body[0]
    assert "设计的流程：" not in text and len(body) <= 2 + uncovered_count
def test_a_mismatching_requirement_still_shows_the_design(...):
    assert "设计的流程：" in text and "处不一致" in text
def test_coverage_rows_list_only_what_is_not_covered(...):
    assert "：有测试走到" not in text
```
已有断言"设计的流程："出现在对得上的需求里的测试，改成新行为。

- [ ] **Step 2: 跑测试确认失败**

Run: `uv run pytest server/tests/test_mcp_tools.py -q -k requirement`
Expected: 新测试 FAIL

- [ ] **Step 3: 实现**

`_requirement_text`：在 `cmp = rq.compare(...)` 之后，`cmp.matches and not r.deletes and r.later is None and not r.errors` 时走短格式：
`需求 {id}「{title}」：设计和实现对得上（功能线 {line_title} [{sid}]）{coverage}。` ——coverage 是"，设计的 N 个结局都有测试走到" /
"；结局有没有测试走到还不知道（…原因…）" / "；这些结局还没有测试走到："加逐条；其后 `_picture_line`、`注意：` 行照旧（有就列），
OpenSpec 外的需求状态提示（`can != r.status`）照旧一行。长格式（有差异、没实现、读不懂、删除块）保留现在的"设计的流程："全文；
"后来被改过"的那段去掉全文回显。

- [ ] **Step 4: 跑测试**

Run: `uv run pytest server/tests/test_mcp_tools.py -q`
Expected: 全过

### Task 3: 服务说明省 token；OpenSpec 只在走向或标题变了时重画

**Files:**
- Modify: `server/src/pystepmap_server/mcp_server.py`（`_BASE`、`_OPENSPEC_REQUIREMENTS`）
- Modify: `server/src/pystepmap_server/mcp_tools.py`（给 OpenSpec 的说明常量，`grep -n "整条重画\|只改了某个步骤" server/src`）
- Modify: `.claude/skills/flow-style/requirements.md:45`、`kit/openspec/flow-rules.yaml`、`docs/claude-code.md`
- Test: `server/tests/test_mcp_tools.py`、`server/tests/test_mcp_stdio.py`、`core/tests/test_kit.py`（凡断言旧句子的）

- [ ] **Step 1: 改测试断言为新句子**

`grep -rn "再用 diff_flows\|只改了某个步骤的内容\|整条重画" server/tests core/tests kit/tests`，把断言换成新句子：
- `_BASE` 里："改完调用 analyze_project 重新分析：结果里就有这次的流程变化，据此告诉用户（只想知道哪些线变了时给 detail=\"summary\"）；要看上次标为已看以来累积的全部变化时才用 diff_flows。"
- OpenSpec："改了带标记的流程代码、让一条功能线的走向或节点标题变了，就把这条线整条重画一块；只改了步骤内部的代码、走向和标题都没变的线不用画。"
再加一条：`assert len(INSTRUCTIONS) <= 旧长度`（在测试里写死改之前量到的长度）。

- [ ] **Step 2: 跑测试确认失败** — Run: `uv run pytest server/tests/test_mcp_tools.py server/tests/test_mcp_stdio.py core/tests/test_kit.py -q`，Expected: FAIL

- [ ] **Step 3: 改上面列的五处文字**，`docs/claude-code.md` 里描述服务说明和 OpenSpec 约定的段落同步。

- [ ] **Step 4: 跑测试** — 同 Step 2，Expected: 全过

### Task 4: flow-style skill 瘦身

**Files:**
- Modify: `.claude/skills/flow-style/SKILL.md`（改成规则卡）
- Create: `.claude/skills/flow-style/examples.md`（挪过去的成对示例和长说明）
- Modify: `core/src/pystepmap/kit.py`（`asset_sources` 加 `"examples"`；装、撤销、清单；`SKILL_SUBS` 按源文本所在文件拆成 `SKILL_SUBS` / `EXAMPLES_SUBS`）
- Modify: `core/hatch_build.py`（`ASSETS` 加 `".claude/skills/flow-style/examples.md": "examples.md"`）
- Test: `kit/tests/test_skill.py`、`core/tests/test_kit.py`

**Interfaces:**
- Produces: `asset_sources()` 的键多一个 `"examples"`；装到别的项目的 `.claude/skills/flow-style/examples.md`。

- [ ] **Step 1: 改测试**

`test_skill_is_split_and_short` 改成：
```python
body = SKILL.read_text(encoding="utf-8").split("---", 2)[2]
assert len(body.encode("utf-8")) <= 6 * 1024
assert "(examples.md)" in body and {"SKILL.md", "examples.md", "dbos.md"} <= set(BLOCKS_BY_FILE)
for rule in ("SM001", "SM002", "SM003", "SM004"):
    assert rule in body
```
`test_kit.py`：装套件后 `.claude/skills/flow-style/examples.md` 存在、在清单里、撤销时删掉；每条 `EXAMPLES_SUBS` 的源文本在 `examples.md` 里对得上（照现有 `SKILL_SUBS` 的那条测试写）。

- [ ] **Step 2: 跑测试确认失败** — Run: `uv run pytest kit/tests/test_skill.py core/tests/test_kit.py -q`，Expected: FAIL

- [ ] **Step 3: 拆文件**

`SKILL.md` 留：frontmatter（description 能触发即可，可以缩短）、一句话原则和为什么、检查什么（钩子、pre-commit、`pystepmap check`）、五个标记各一两行、四条规则各自禁止 / 允许什么（每条至多一个最短的 ok 例子，照 test_skill 的标注规矩标注）、"检查器查不出来的写法"列成短条、怎么拆步骤（短条）、改完必须做的事、指向 `examples.md`、`dbos.md`、`routes.md`、`requirements.md` 的链接各一行。其余（每条规则的违规 / 改法成对示例、长说明）原样挪进 `examples.md`，开头一行说明它是什么。代码块的标注格式不变（test_skill 会把每个块放进临时项目跑检查）。

- [ ] **Step 4: 改 kit** — `asset_sources`（打包和仓库两种）、写入列表（`kit.py` 185 行附近）加 `examples.md`，用 `render(..., EXAMPLES_SUBS, cmd)`；`hatch_build.py` 的 `ASSETS` 加一项。

- [ ] **Step 5: 跑测试** — Run: `uv run pytest kit/tests core/tests/test_kit.py -q`，Expected: 全过

---

## 第二部分：AI 的测试进平台（spec 一）

### Task 5: 记录插件：旧版 Python 不出错、记下这次有没有缩小范围、安静模式

**Files:**
- Modify: `core/src/pystepmap/trace.py`（106 行起的 `_MON`、`pytest_configure`、`pytest_terminal_summary`，新增 `pytest_sessionfinish`）
- Modify: `core/src/pystepmap/progress.py`（新增两个读取函数）
- Test: `core/tests/test_trace.py`、`core/tests/test_progress.py`

**Interfaces:**
- 记录文件新增两种行（格式只加不改，核对、运行路径都不看）：
  - `{"unsupported": "python 3.11"}`：被测项目的 Python 没有 `sys.monitoring`；插件什么都不记。
  - `{"selection": {"narrowed": [原因…], "complete": bool}}`：pytest 结束时写一行（xdist 只在主进程写：`config` 没有 `workerinput`）。
- Produces（`trace.py`）：`narrowing_reasons(config) -> list[str]`。原因写法：`"-k"`、`"-m"`、`"--lf"`、`"--sw"`、`"--deselect"`（出现在 `config.invocation_params.args` 里，含 `-kfoo`、`--last-failed`、`--stepwise`、`--sw-skip` 这些写法；ini 的 addopts 里的不算）；`"路径 tests/test_x.py"`（`config.args_source` 是 ARGS，且某个参数带 `::`、是文件、或是一个既不是 rootpath、也不包含任一 testpaths 目录的目录）；`"子目录"`（args_source 是 INVOCATION_DIR 且 invocation_dir 不是 rootpath）。
- `complete = exitstatus in (0, 1) and not session.shouldstop and not session.shouldfail`。
- `PYSTEPMAP_QUIET=1`：`pytest_terminal_summary` 只在插件出错时说话。
- Produces（`progress.py`）：`read_selection(path: Path) -> dict | None`（几行时合并：narrowed 取并集、complete 取全部为真；没有这种行时 None）；`read_unsupported(path: Path) -> str | None`。

- [ ] **Step 1: 写测试**（`test_trace.py` 照现有用子进程跑 pytest 的写法）
```python
def test_plugin_imports_and_stays_quiet_without_sys_monitoring(tmp_path):
    # 子进程：python -c "import sys; del sys.monitoring; import pytest, sys as s; s.exit(pytest.main([...,'-p','pystepmap.trace']))"
    # 断言：退出码 0（测试照常跑完），记录文件里有 {"unsupported": "python 3.x"} 一行、没有执行记录
@pytest.mark.parametrize("args, narrowed", [
    ([], []), (["tests"], []), (["tests/test_a.py"], ["路径 tests/test_a.py"]), (["tests/test_a.py::test_x"], ["路径 tests/test_a.py::test_x"]),
    (["-k", "x"], ["-k"]), (["-m", "slow"], ["-m"]), (["--lf"], ["--lf"]),
])
def test_selection_line(tmp_path, args, narrowed):  # 项目的 ini 写 testpaths = tests
    assert read_selection(trace)["narrowed"] == narrowed and read_selection(trace)["complete"] is True
def test_ini_addopts_marker_does_not_count_as_narrowing(tmp_path):  # ini addopts = -m "not slow"
    assert read_selection(trace)["narrowed"] == []
def test_stopping_early_is_not_complete(tmp_path):  # -x，第一个测试失败
    assert read_selection(trace)["complete"] is False
def test_quiet_mode_prints_no_summary_line(tmp_path):  # PYSTEPMAP_QUIET=1
    assert "pystepmap 记录：" not in out
```
`test_progress.py`：`read_selection` 合并两行（一行 narrowed ["-k"] complete True，一行 [] False）得 `{"narrowed": ["-k"], "complete": False}`；没有时 None；`read_unsupported` 读到 `"python 3.11"`。

- [ ] **Step 2: 跑测试确认失败** — Run: `uv run pytest core/tests/test_trace.py core/tests/test_progress.py -q`，Expected: FAIL

- [ ] **Step 3: 实现**：`_MON = getattr(sys, "monitoring", None)`，`_EV` 等跟着改成取不到时 None；`pytest_configure` 里两个环境变量都在、`_MON is None` 时写头行和 unsupported 行后返回；其余照上面接口写。

- [ ] **Step 4: 跑测试** — 同 Step 2，再 `uv run pytest server/tests/test_runner.py -q`（插件被平台复制成 `pystepmap_trace_plugin`），Expected: 全过

### Task 6: runner：输出透传、保留缓存、记下测试开始了几秒

**Files:**
- Modify: `server/src/pystepmap_server/runner.py`（`_environment` 263 行、`_pump` 279 行、`run_tests` 423 行、`_Run`、`set_phase`、`running`）
- Test: `server/tests/test_runner.py`

**Interfaces:**
- Produces: `run_tests(root, command, *, graph_path, trace_path, plugin_dir, timeout, cancel, output=None, scratch=None, only_path=None, echo: BinaryIO | None = None, keep_caches: bool = False, quiet: bool = False) -> RunResult`。
  - `echo`：读到的每一块原样写进去并 flush（不按行处理、不截断）；stdout / stderr 仍合在一个管道里（spec 说"各归各"，这里合并：Bash 工具两样都收，`| tail` 时汇总也在最后；在 spec 第 4 节记一句）。
  - `keep_caches=True`：`PYTEST_ADDOPTS` 只加 `-p pystepmap_trace_plugin`，不设 `PYTHONDONTWRITEBYTECODE`。
  - `quiet=True`：设 `PYSTEPMAP_QUIET=1`。
  - `timeout` 可以是 `math.inf`。
- Produces: `running(home, project_id)` 多一项 `"testing_seconds": float | None`（阶段是 testing 时，从进入 testing 起的秒数，保留 1 位；其余 None）。`set_phase` 在阶段变化时记下 `time.monotonic()`。`api.py` 的 `GET …/runs` 原样带出这一项（查它怎么组装 running，缺就补上）。

- [ ] **Step 1: 写测试**
```python
def test_echo_gets_every_byte_and_the_tail_still_fills(tmp_path): # command: printf 'a\nb' ; 断言 echo.getvalue() == b"a\nb"，tail 里有 "a"
def test_keep_caches_leaves_the_cache_provider_on(tmp_path):      # 断言 env 里 PYTEST_ADDOPTS 不含 no:cacheprovider、没有 PYTHONDONTWRITEBYTECODE
def test_quiet_sets_the_env(tmp_path):                            # PYSTEPMAP_QUIET == "1"
def test_running_reports_seconds_since_testing_started():         # launch 一个假 target：set_phase testing 后 sleep 0.2，running()["testing_seconds"] >= 0.2；preparing 时为 None
```
（查 env 的办法：command 写 `env > out.txt`，读文件。）

- [ ] **Step 2: 跑测试确认失败** — Run: `uv run pytest server/tests/test_runner.py -q`，Expected: FAIL
- [ ] **Step 3: 实现**（按接口）
- [ ] **Step 4: 跑测试** — 同 Step 2 加 `server/tests/test_api.py -q -k run`，Expected: 全过

### Task 7: 运行的种类、清理规则、线的指纹

**Files:**
- Modify: `server/src/pystepmap_server/store.py`（`prune_runs` 1082 行、新函数）
- Create: `server/src/pystepmap_server/merged.py`（本任务只放 `run_kind`、`line_print`、`line_prints`，Task 8 接着写）
- Modify: `server/src/pystepmap_server/testflows.py`（`save_run` 加 `via`；新步骤 `note_line_prints`；`prune_old_runs` 的标题和参数；`run_project_tests` 里在 `save_run` 之前调 `note_line_prints`）
- Test: `server/tests/test_store.py`、`server/tests/test_merged.py`（新建，夹具照 `test_flows.py` 那样在文件里写，不放 conftest）、`server/tests/test_flows.py`

**Interfaces:**
- Produces（`merged.py`）：
  - `run_kind(run: dict) -> Literal["full", "line", "cli"]`：`scope` 为 None → full；`scope.get("kind") == "cli"` → cli；否则 line。
  - `line_print(graph: ProjectGraph, root: Path, line: FlowLine) -> str | None`：`line_entries(graph, line)` 的每个函数，加上它们的 `call_targets`（只一层），按函数 key 排序，读源文件里 `line`–`end_line` 的文本，拼起来的 sha1 十六进制；有文件读不了时 None。同一次调用里同一个文件只读一次。
  - `line_prints(graph, root, sids: Iterable[str]) -> dict[str, str]`（读不了的线不放）。
- Produces（`store.py`）：`prune_runs(project_id: str, keep: int, keep_cli: int) -> int`：全量（scope 为空）留最新 `keep` 次；只跑一条线的留最新 `keep` 次；命令行的部分运行里，id 大于最近一次有路径的全量运行的留最新 `keep_cli` 次，其余留最新 `keep` 次。`runs_with_paths_after(project_id: str, after_id: int | None) -> list[dict]`：`paths_size` 不为空、id 大于 after_id（None 时全部）的运行信息，新的在前。
- Produces（`testflows.py`）：`KEEP_CLI_RUNS = 50`；`save_run(store, project, prepared, record, mark=None, via: str = "platform") -> int`（`via == "cli"` 时 `summary["via"] = "cli"`）；`@step note_line_prints(root: str, prepared: dict, record: dict, mark=None) -> dict`：record 有路径和函数索引时，按 `prepared["graph_path"]` 那张图算这次走过的每条线（入口函数被名字非空的测试执行过）的指纹，返回 `{**record, "summary": {**summary, "line_prints": {sid: print}}}`；否则原样返回。`prune_old_runs` 标题改成字面量 `"清理旧的运行（全量、单条线各留最近 5 次，命令行的部分运行留最近一次全量之后的最多 50 次）"`。

- [ ] **Step 1: 写测试**
```python
# test_store.py
def test_prune_keeps_cli_runs_after_the_latest_full_run(store, pid):
    # 依次加：全量 A、命令行部分 ×7、全量 B、命令行部分 ×60、只跑一条线 ×7（用 NewRun，paths 给一个最小的运行路径让 paths_size 非空）
    store.prune_runs(pid, keep=5, keep_cli=50)
    # 断言：全量剩 A、B；B 之后的命令行部分运行剩最新 50 次；B 之前的命令行部分运行剩最新 5 次；单条线剩 5 次
def test_runs_with_paths_after(store, pid): ...
# test_merged.py
def test_run_kind(): assert [run_kind({"scope": s}) for s in (None, {"kind": "cli"}, {"line": "line:x"})] == ["full", "cli", "line"]
def test_line_print_changes_with_the_source_of_entries_and_direct_callees_only(tmp_path):
    # 两条线的项目（转账示例 + test_shared.py 里 EXTRA 那样的 extra.py）：改 quote_fee 里一个常量 → 它那条线的指纹变、转账那条不变；
    # 改 fee_of（quote_fee 直接调用）→ 两条都变；改 fee_of 调用的更深一层函数（在 extra.py 里加一层）→ 都不变
# test_flows.py
def test_a_run_stores_the_prints_of_the_lines_it_walked(store, transfer):
    r = run_now(store, pid); s = store.get_run(pid, r["run_id"])["summary"]
    assert set(s["line_prints"]) == {"line:transfer_workflow.py::TransferWorkflow.run"} and "via" not in s
```
- [ ] **Step 2: 跑测试确认失败** — Run: `uv run pytest server/tests/test_store.py server/tests/test_merged.py server/tests/test_flows.py -q -k "prune or kind or print"`，Expected: FAIL
- [ ] **Step 3: 实现**（按接口；`run_project_tests` 里 `record` 定下来之后、`remove_run_files` 之前 `record = note_line_prints(found["project"]["root"], prepared, record, mark)`）
- [ ] **Step 4: 跑测试并检查流程代码** — 同 Step 2；`uv run pystepmap check . --files server/src/pystepmap_server/testflows.py`，Expected: 通过

### Task 8: 合起来看（`merged.py`）

**Files:**
- Modify: `server/src/pystepmap_server/merged.py`
- Test: `server/tests/test_merged.py`

**Interfaces:**
- Consumes: Task 7 的 `run_kind`、`line_prints`、`store.runs_with_paths_after`；`shared.Uncovered`、`shared.place_run_functions`、`shared.line_entries`；`store.run_function_index`。
- Produces:
```python
@dataclass(frozen=True)
class LineState:
    state: Literal["none", "stale", "ok"]   # 没有测试走过 / 改过之后没再跑过测试 / 有测试走过
    last_run: int | None                    # 最近一次走过它的运行
    missed: int                             # 合起来看确定没走到的结局个数

class MergedView:
    base: dict | None           # 最近一次有路径的全量运行的信息；没有时 None
    partials: list[dict]        # 它之后有路径的部分运行，新的在前
    older_pruned: bool          # 命令行的部分运行到了 50 次上限（可能有更早的被清理了）
    def outcomes(self, line_sid: str | None = None) -> list[Outcome]   # 合起来没走到的（含 uncertain 的）；不是这张图里的线抛 LookupError
    def line_state(self, line_sid: str) -> LineState
    def states(self) -> dict[str, LineState]
    def basis_text(self) -> str
    def tests_on_line(self, line_sid: str) -> list[str]                # 合起来的名单（Task 9 给 pick_line_tests 用）
    def split_for_run(self, run_id: int, line_sid: str | None) -> tuple[list[Outcome], int]
        # 一次部分运行自己的没走到的里：(合起来也没走到的, 合起来有别的运行走到的个数)

def merged_view(store: Store, project_id: str, analysis_id: int, graph: ProjectGraph, root: Path,
                uncovered: Callable[[int], Uncovered | None]) -> MergedView | None   # 一次有路径的运行都没有时 None
```
- 规则（照 spec 一第 5 节）：
  - 参与的运行：`base` 加 `partials`；没有 base 时只有 partials。
  - 每次运行"执行过的函数"：`place_run_functions(graph, meta, index["functions"])` 放到图上的函数，限于名字非空的测试用过的下标；转成函数 sid。
  - 一个结局（函数 sid, 节点 sid）：base 不列它、或者某次执行过这个函数的部分运行不列它 → 走到；否则有下结论的运行（base；执行过这个函数的部分运行）里有一次列它且 `uncertain=False` → 没走到；都没有下结论的运行时，取最新一次运行列出的那条原样；其余 → 说不准（`uncertain=True`，`added` 取任一次为真）。
  - 一条线：没有一次运行执行过它的入口函数 → none；最近一次走过它的运行的 `summary["line_prints"][sid]` 存在且和 `line_print(现在的图, root, line)` 不同 → stale；没有存指纹 → 不算 stale；其余 ok。`missed` 数 `outcomes(sid)` 里 `uncertain=False` 的。
  - `tests_on_line`：每次运行的函数索引里，测试 → 执行过的函数；同一个测试取最新那次；执行过这条线入口函数的测试，按字母排序。
  - `basis_text`：`"全量 #22（12-08 14:03）+ 之后 7 次部分运行"`；没有部分运行时 `"全量 #22（12-08 14:03）"`；没有全量时 `"还没跑过全量，只看了 3 次部分运行"`；`older_pruned` 时末尾加 `"（更早的部分运行已清理）"`。时间按 `finished_at` 的本地时间 `MM-DD HH:MM`。
  - 缓存由调用者给的 `uncovered` 负责（api 的 overlay、mcp 的 `_uncovered_of`）；`merged_view` 自己按 `(analysis_id, tuple(运行 id))` 在模块里留最近 4 份结果（`OrderedDict`，线程锁），`line_print` 结果按 `(analysis_id, 文件 mtime 元组)` 不缓存也行——实现定，但要满足 Task 13 的预算。

- [ ] **Step 1: 写测试**（夹具 `two_lines`：转账示例拷贝 + `extra.py`（`quote_fee`，两个结局"手续费较高" / "手续费正常"）+ `tests/test_extra.py` 只测"手续费正常"那条；用 `run_project_tests` 跑全量（测试命令只给 `tests/test_transfer.py`）；部分运行用辅助函数 `add_partial_run(store, pid, test_path)`：把测试命令换成只跑 test_path 的那条并确认、`run_project_tests` 跑一次、再用 sqlite 把这次的 `scope_json` 改成 `{"kind": "cli"}`——路径、函数索引、线的指纹都是真的）
```python
def test_no_runs_no_view(store, two_lines): assert merged_view(...) is None
def test_full_base_only(store, two_lines):  # 全量命令只跑 tests/test_transfer.py
    v = merged_view(...)
    assert v.line_state(FEE).state == "none" and v.line_state(TRANSFER).state == "ok"
    assert [o.title for o in v.outcomes(TRANSFER) if not o.uncertain] == ["超过单笔限额"]
def test_a_partial_run_adds_coverage_without_removing_any(store, two_lines):  # 再加一次只跑 tests/test_extra.py 的部分运行
    v = merged_view(...)
    assert v.line_state(FEE).state == "ok" and v.line_state(FEE).missed == 1
    assert [o.title for o in v.outcomes(TRANSFER) if not o.uncertain] == ["超过单笔限额"]  # 部分运行没把转账那条线的变成"没走到"
    assert v.basis_text().endswith("+ 之后 1 次部分运行")
def test_partial_runs_do_not_turn_uncertain_into_missed(...):  # 全量之后改转账代码让某结局 uncertain，再加一次只跑 extra 的部分运行：那个结局仍 uncertain
def test_changed_line_is_stale_until_run_again(...):  # 改 quote_fee 的常量 → stale；再加一次跑 extra 的部分运行 → ok
def test_only_partial_runs(...): assert v.basis_text() == "还没跑过全量，只看了 1 次部分运行" and v.line_state(TRANSFER).state == "none"
def test_split_for_run(...):  # 部分运行（只跑 extra）自己的没走到里，转账那条线的结局都"由别的运行走到"
    missed, elsewhere = v.split_for_run(partial_id, None); assert elsewhere > 0 and all(o.function != TRANSFER_FN or ... for o in missed)
def test_tests_on_line_prefers_the_newest_record(...): ...
def test_outcome_removed_after_the_run_is_not_reported_covered(...):  # Review Focus 5：删掉一个结局后它不在 outcomes 里，也不被算走到；新增的结局 added=True
```
- [ ] **Step 2: 跑测试确认失败** — Run: `uv run pytest server/tests/test_merged.py -q`，Expected: FAIL
- [ ] **Step 3: 实现**（按接口和规则）
- [ ] **Step 4: 跑测试** — 同 Step 2，Expected: 全过

### Task 9: 用上合起来看：平台接口、MCP、挑一条线的测试

**Files:**
- Modify: `server/src/pystepmap_server/api.py`（`GET …/runs/{id}/uncovered` 857 行、`GET …/requirements` 877 行、新接口 `GET …/test-state`、项目信息 483 行加 `busy_with`）
- Modify: `server/src/pystepmap_server/testflows.py`（`pick_line_tests` 用 `MergedView.tests_on_line`）
- Modify: `server/src/pystepmap_server/mcp_tools.py`（`list_flows`、`project_status`、`uncovered_outcomes`、`_outcome_coverage`、`run_line_tests` 的结果；新方法 `_merged(v)`）
- Modify: `server/src/pystepmap_server/locks.py`（holder 文件）
- Modify: `docs/claude-code.md`、`docs/platform.md`（对应段落）
- Test: `server/tests/test_api.py`、`server/tests/test_mcp_tools.py`、`server/tests/test_flows.py`、`server/tests/test_locks.py`

**Interfaces:**
- Consumes: Task 8 的 `merged_view`、`MergedView`、`LineState`。
- Produces（`locks.py`）：`write_holder(home: Path, project_id: str, what: str) -> None`（`locks/<id>.holder`，JSON `{"pid", "what"}`，0600）；`clear_holder(home, project_id) -> None`；`holder(home, project_id) -> str | None`（锁被拿着、文件在、pid 还活着时返回 what，否则 None）。
- Produces（api）：
  - `GET /api/projects/{id}/test-state` → `{"basis": str | null, "base_run": int | null, "partial_runs": int, "lines": {sid: {"state": "none"|"stale"|"ok", "last_run": int|null, "missed": int}}}`；没有分析 404；一次有路径的运行都没有时 `basis` 为 null、`lines` 里每条线 `state: "none"`。
  - `GET …/runs/{id}/uncovered`：部分运行（line、cli）返回 `{"outcomes": split_for_run 的第一项, "stale", "elsewhere": 第二项}`；只跑一条线的运行问别的线照旧 409 scoped；命令行的部分运行任何线都能问。全量运行照旧，`elsewhere` 为 0。
  - `GET …/requirements`：结局的测试情况用合起来看（`requirements_view` 的 missed 参数换成一个和 `Uncovered.outcomes(line)` 同签名的对象——`MergedView` 已经有 `outcomes(line_sid)`；run id 参数换成 `basis_text`，看 `requirements_view` 怎么用它，文字跟着改）。
  - 项目信息多 `"busy_with": "cli_tests" | null`（`holder(...)`）；拿着锁的是命令行时 `analyzing` 为 false。
- Produces（mcp_tools）：
  - `list_flows`：state none 的行尾加 `  ✗ 没有测试走过`，stale 的加 `  ↻ 改过之后没再跑过测试`；有任一标记时标题行下加 `测试情况：{basis_text}`。没有任何运行时不加标记、不加这一行。
  - `project_status`：最近一次全量运行那段后面加一行 `合起来看（{basis_text}）：{n_none} 条功能线没有测试走过，{n_stale} 条改过之后没再跑过测试。`
  - `uncovered_outcomes`：改用合起来看，开头一行 `按{basis_text}合起来看：`；其余格式不变。
  - `_outcome_coverage`：用合起来看，第二项的第一行 `（按{basis_text}）`。
  - `run_line_tests` 的结果：没走到的结局用 `split_for_run(run_id, sid)`，另起一行 `另有 {elsewhere} 个由别的测试走到。`（为 0 时不写）；末尾那句改成 `注意：只跑了走过这条线的测试；名单按最近一次全量和之后的运行挑，用 pystepmap test 跑过一次的新测试下次就在名单里。`
- `pick_line_tests`：`tests = merged_view(...).tests_on_line(line)`；没有任何有路径的运行时仍是 `no_full_run`，原因改成"还没有有记录的测试运行：先运行一次全部测试，或用 pystepmap test 跑一次"。

- [ ] **Step 1: 写测试**（用 Task 8 的 `two_lines` 夹具和造运行的办法；mcp 用现有的 `Tools` 夹具）
```python
def test_test_state_endpoint(client, ...):   # 全量只跑转账 → FEE none、TRANSFER ok；basis 以 "全量 #" 开头
def test_uncovered_of_a_partial_run_hides_what_others_covered(client, ...):  # elsewhere > 0；outcomes 里没有转账那条线的结局
def test_requirements_coverage_uses_the_merged_view(client, ...):
def test_busy_with_cli(client, ...):  # write_holder + try_lock_project 拿着锁：busy_with == "cli_tests" 且 analyzing is False；放锁后 None
def test_list_flows_marks_lines_without_tests(tools, ...):
    text = tools.call("list_flows", {}); assert "算手续费" in text and "✗ 没有测试走过" in text and "测试情况：全量 #" in text
def test_list_flows_without_runs_has_no_marks(tools, ...): assert "✗" not in text and "测试情况" not in text
def test_project_status_counts(tools, ...): assert "1 条功能线没有测试走过，0 条改过之后没再跑过测试" in text
def test_run_line_tests_text_counts_outcomes_covered_elsewhere(...):  # 直接测 _line_run_text 用的那段，假平台返回 elsewhere
def test_pick_line_tests_finds_a_test_first_seen_in_a_partial_run(store, ...):  # 新测试只在命令行部分运行里出现过 → 在名单里
def test_holder_is_ignored_when_the_process_is_gone(tmp_path):  # 写一个不存在的 pid → holder() is None
```
- [ ] **Step 2: 跑测试确认失败** — Run: `uv run pytest server/tests/test_api.py server/tests/test_mcp_tools.py server/tests/test_flows.py server/tests/test_locks.py -q -k "merged or test_state or busy_with or marks or counts or elsewhere or partial or holder or pick"`，Expected: FAIL
- [ ] **Step 3: 实现**（按接口；`mcp_tools._merged(v)` 用 `self._uncovered_of` 当 `uncovered`）
- [ ] **Step 4: 跑测试** — Run: `uv run pytest server/tests -q`（后台，约 1.5 分钟），Expected: 全过；`uv run pystepmap check . --files server/src/pystepmap_server/testflows.py` 通过

### Task 10: `pystepmap test`

**Files:**
- Modify: `server/src/pystepmap_server/testflows.py`（新流程 `run_cli_tests` 和它要的步骤、判断；`run_test_command` 加参数）
- Create: `server/src/pystepmap_server/clitests.py`（命令行的胶水：解析、找项目、在线程里跑流程、Ctrl+C、不记录地照跑、打印汇总）
- Modify: `server/src/pystepmap_server/shared.py`（把 `mcp_tools._containing` 挪来叫 `containing_project`，mcp_tools 改用它）
- Modify: `core/src/pystepmap/cli.py`（子命令 `test`）
- Modify: `docs/cli.md`（新命令一节）、`docs/platform.md`（命令行的运行、存多少）、`README.md`（命令列表）
- Test: `server/tests/test_cli_tests.py`（新建）

**Interfaces:**
- Consumes: Task 5 `read_selection`、`read_unsupported`；Task 6 `run_tests(echo=, keep_caches=, quiet=)`；Task 7 `note_line_prints`、`save_run(via=)`、`KEEP_CLI_RUNS`；Task 8 `merged_view`；Task 9 `write_holder` / `clear_holder`。
- Produces（`testflows.py`）：
  - `run_test_command(store, project, prepared, cancel, timeout, mark=None, echo: BinaryIO | None = None, keep_caches: bool = False, quiet: bool = False) -> dict`，透传给 `run_tests`。
  - `@condition command_hides_plugin(command: str) -> bool`（`pythonpath_hint(command) != ""`），title `"命令把记录插件挡住了？"`。
  - `@condition plugin_failed_to_load(ran: dict) -> bool`：`ran["exit_code"] == 4` 且输出里有 `f'Error importing plugin "{runner.PLUGIN_MODULE}"'`，title `"记录插件没挂上？"`。
  - `@step decide_cli_scope(prepared: dict, ran: dict, mark=None) -> dict`：`read_selection(prepared["trace_path"])` 不为 None、`narrowed == []`、`complete`、`ran["status"] == "finished"` 时返回 `{**prepared, "scope": None}`，否则 `{**prepared, "scope": {"kind": "cli"}}`。title `"看这次是不是全量"`。
  - `@step say_cli_is_running(store, project_id, mark=None) -> None` / `@step stop_saying_cli_is_running(store, project_id) -> None`：`write_holder(..., "cli_tests")` / `clear_holder`。
  - `@workflow run_cli_tests(store: Store, project_id: str, command: str, cwd: str, *, cancel: threading.Event, echo: BinaryIO, analyzer: Analyzer | None = None) -> dict`：
    取项目 → 拿锁（busy → failed `busy`）→ say_cli_is_running → 图过期就重新分析（同 `run_project_tests` 那几步；失败 → failed，code 照旧）→ command_hides_plugin → failed `hides_plugin` → prepare_run（`ALL_TESTS`）→ run_test_command（项目 dict 换成 `{**project, "root": cwd, "test_command": command}`，`timeout=math.inf`、`echo`、`keep_caches=True`、`quiet=True`）→ plugin_failed_to_load → failed `plugin_import` → 没跑完：describe_unfinished_run；跑完：read_and_verify / 读不了 / 没收到记录 / summarize_run（同平台）→ note_line_prints → decide_cli_scope → remove_run_files → save_run(`via="cli"`)→ prune_old_runs → stop_saying_cli_is_running → unmark_busy → `outcome("ok", run_id=…, exit_code=ran["exit_code"], status=record["status"], full=scope is None, analysis_id=…)`。
    每个 failed 出口之前都 remove_run_files（准备过的话）、stop_saying_cli_is_running、unmark_busy；`plugin_import` 的 outcome 带 `exit_code`。保存时 `StoreError` / `ProjectMissingError` → failed `storage`，带 `exit_code`。
- Produces（`clitests.py`）：
  - `main(argv: list[str]) -> int`：`argv` 是 `test` 之后的参数。`[--project X] -- 命令…`；没有命令 → 打印用法、返回 2。一个参数原样当命令，多个 `shlex.join`。
  - `command_of(args: list[str]) -> str`
  - `summary_lines(store, project: dict, run_id: int) -> list[str]`：照 spec 一第 4 节"汇总"的样子；用 `merged_view`；这次走到的线按 `missed` 从多到少列至多 5 条，多的写 `  另有 N 条`；核对不一致时加 `图和实际执行不一致：…`（措辞同 `mcp_tools._line_run_text`）；最后一行 `另有 X 条功能线没有任何测试走过，Y 条改过之后没再跑过测试（MCP 的 list_flows 里有标记）`，两个都是 0 时不写、一个是 0 时只写另一个。全量时第一行写 `记下全量运行 #N（…）`，部分写 `记下运行 #N（…）`。
  - 流程在线程里跑，主线程 `join(0.2)` 循环；`KeyboardInterrupt` → `cancel.set()` 继续等，结束后返回 130。
  - 不记录照跑（一行 `pystepmap：{原因}，这次没有记录` 之后 `subprocess.call(["/bin/sh", "-c", command], cwd=cwd)` 继承 stdio、返回它的退出码）：找不到项目（原因 `这个目录不在平台的项目里（用 MCP 的 analyze_project 添加）`）、failed `busy`（`平台或 MCP 正在分析或跑这个项目的测试`）、`hides_plugin`（`命令里给 PYTHONPATH 赋了值、没接上原来的，挡住了记录插件；要记录就写成 pystepmap test -- 'PYTHONPATH=src:$PYTHONPATH …'`）、分析 / 准备失败（原因用 outcome 的 reason）、流程开始前的任何异常。
  - `plugin_import`：打印 `pystepmap：记录插件没挂上（被测项目的 Python 低于 3.12？），不带它重跑一遍，这次没有记录`（命令里有 `&&` / `;` 时加 `；命令里 && 前面的部分会再跑一次`），再照跑。
  - 其余 failed（storage 等）：`pystepmap：测试跑完了，但没记下来（原因）`，返回 outcome 里的 `exit_code`。
  - 记录里有 unsupported 行（`read_unsupported`）时：这次的运行照存（"出错"、说明用 testflows 已有的说法加"被测项目的 Python 是 x，低于 3.12，记录插件记不了"），汇总只打这一行原因。
- Produces（`core/cli.py`）：`t = sub.add_parser("test", help="跑测试命令并把走过的路径记进平台：pystepmap test -- uv run pytest tests -q")`，`t.add_argument("--project")`，`t.add_argument("command", nargs=argparse.REMAINDER)`；`_cmd_test` 去掉开头的 `--` 后调 `pystepmap_server.clitests.main`，返回它的退出码。Windows 上（`os.name != "posix"`）直接说不支持、照跑命令。

- [ ] **Step 1: 写测试**（`test_cli_tests.py`；`PYSTEPMAP_HOME` 指到 tmp；转账示例拷贝 + 两线夹具；`capfd` 收输出；调 `clitests.main` 时 `monkeypatch.chdir(项目目录)`）
```python
PY = shlex.quote(sys.executable)
def test_a_full_cli_run_is_recorded_as_full(...):
    code = main(["--", f"{PY} -m pytest tests -q"])
    out = capfd.readouterr().out
    assert code == 0 and "9 passed" in out and "pystepmap：记下全量运行 #" in out
    run = store.latest_full_run(pid); assert run["summary"]["via"] == "cli" and run["scope"] is None
    assert len([l for l in out.splitlines() if l.startswith("pystepmap：") or l.startswith("  ")]) <= 6
def test_one_file_is_a_partial_run(...):  # tests/test_extra.py → scope {"kind": "cli"}，汇总写"走到 1 条功能线"、"算手续费 — 还有 1 个结局没有测试走到"
def test_failing_tests_keep_their_exit_code(...):  # 改一个测试让它失败 → main 返回 1，运行状态 tests_failed
def test_last_failed_reruns_only_the_failures(...):  # 先失败一次，再 --lf：输出里 "1 failed" 且不是全部用例；记成部分运行（Review Focus 2）
def test_stop_on_first_failure_is_partial(...):  # -x
def test_unknown_directory_runs_without_recording(tmp_path, ...):  # 不在任何项目里：照跑、退出码照旧、一行 "这个目录不在平台的项目里"
def test_busy_project_runs_without_recording(...):  # 先 try_lock_project 拿着锁：照跑、"正在分析或跑这个项目的测试"、库里没多运行（Review Focus 4）
def test_pythonpath_override_runs_without_recording(...):  # 命令 'PYTHONPATH=. {PY} -m pytest tests -q' 作为一个参数
def test_old_python_still_runs_the_tests(...):  # 命令用 {PY} -c "import sys; del sys.monitoring; import pytest; sys.exit(pytest.main(['tests','-q']))"：退出码 0，一行说明（Review Focus 1）
def test_plugin_import_failure_reruns_without_it(monkeypatch, ...):  # 让 runner.PLUGIN_MODULE 指向不存在的模块名：输出里有重跑那句，退出码 0，库里没多运行
def test_ctrl_c_stops_the_group_and_releases_the_lock(...):  # 命令是一个 sleep 30 的测试；另一个线程 0.5 秒后对主线程发 SIGINT（signal.pthread_kill）：返回 130，锁放了，存了一条 cancelled（Review Focus 3）
def test_holder_is_written_while_running_and_cleared_after(...):
def test_command_of(): assert command_of(["a b && c"]) == "a b && c" and command_of(["uv", "run", "pytest", "tests/x y.py"]) == "uv run pytest 'tests/x y.py'"
def test_usage_without_a_command(): assert main([]) == 2
```
- [ ] **Step 2: 跑测试确认失败** — Run: `uv run pytest server/tests/test_cli_tests.py -q`，Expected: FAIL
- [ ] **Step 3: 实现流程和步骤**（按接口），`uv run pystepmap check . --files server/src/pystepmap_server/testflows.py` 通过
- [ ] **Step 4: 实现 `clitests.py`、`containing_project`、`core/cli.py` 子命令**
- [ ] **Step 5: 跑测试** — Run: `uv run pytest server/tests/test_cli_tests.py server/tests/test_flows.py -q`，Expected: 全过（含 `test_pystepmap_mcp_and_the_analysis_worker_never_load_the_test_runner`）
- [ ] **Step 6: 写文档** — `docs/cli.md` 新一节：用法、一个参数 / 多个参数、什么时候不记录、什么时候算全量、存多少；`docs/platform.md` 运行一节补"命令行的运行"和"合起来看"；README 命令列表加 `test`。

### Task 11: 告诉 AI

**Files:**
- Modify: `server/src/pystepmap_server/mcp_server.py`（`instructions_for`、`run` 里调用处）
- Modify: `docs/claude-code.md`（服务说明多的那句、权限前缀、`list_flows` 标记、`uncovered_outcomes` 和需求改用合起来看）
- Test: `server/tests/test_mcp_tools.py` 或 `server/tests/test_mcp_stdio.py`（看 `instructions_for` 现有测试在哪）

**Interfaces:**
- Produces: `instructions_for(cwd: Path | None, store: Store | None = None, command: str | None = None) -> str`：当前目录属于 `store` 里已添加的项目（`containing_project`）时，在末尾加
  `f"在这个项目里跑测试时，在命令前加 `{command} test --`（例如 `{command} test -- uv run pytest tests/x.py -q`）：输出和退出码不变，平台会记下测试走过的路径，最后几行说哪些功能线还缺测试。"`；否则不加。
- Produces: `pystepmap_command() -> str`：`Path(sys.executable).with_name("pystepmap")` 存在时它的绝对路径（含空格时 `shlex.quote`），否则 `"pystepmap"`。

- [ ] **Step 1: 写测试**
```python
def test_instructions_mention_pystepmap_test_only_inside_an_added_project(store, transfer):
    pid = add(store, transfer)
    assert "test --" in instructions_for(transfer / "tests", store, "/x/pystepmap")
    assert "test --" not in instructions_for(tmp_path / "other", store, "/x/pystepmap")
    assert "/x/pystepmap test --" in instructions_for(transfer, store, "/x/pystepmap")
```
- [ ] **Step 2: 跑测试确认失败**；**Step 3: 实现**（`run()` 里传 `store` 和 `pystepmap_command()`）；**Step 4: 跑测试**（同文件，全过）
- [ ] **Step 5: 文档** — `docs/claude-code.md` 写明：可以放行 `Bash(<路径> test -- uv run pytest:*)`，不要放行 `Bash(<路径> test:*)`（等于放行 `--` 后面任何命令）。

### Task 12: 前端：剩余时间、侧栏标记、命令行的运行、部分运行的"另有 N 个"

**Files:**
- Modify: `web/src/api.ts`（`RunningInfo.testing_seconds`、`TestState` 类型和 `fetchTestState`、项目信息的 `busy_with`、uncovered 结果的 `elsewhere`、运行 scope 的 `kind`）
- Modify: `web/src/runview.ts`（估算和文字）、`web/src/elapsed.ts`（`useRemaining`）、`web/src/runstate.ts`（读 test-state：打开项目、运行结束、分析完成时）
- Modify: `web/src/components/RunAllBar.vue`、`RunPanel.vue`、`LineList.vue`
- Test: `web/src/runview.test.ts`（没有就新建）、`web/src/api.test.ts`、`web/src/runstate.test.ts`

**Interfaces:**
- Produces（`runview.ts`）：
```ts
export function referenceSeconds(runs: RunInfo[], scope: LaunchScope | null): number | null
  // scope.line === null（全部）：最近一次 status 为 ok / tests_failed 的全量运行的 summary.seconds；
  // 一条线：最近一次同一条线、同样状态的运行；没有 → null
export function estimateRemaining(p: { done: number; collected: number | null }, t: number | null, L: number | null): number | null
  // f = done / collected；R1 = max(L*(1-f), L-t)；R2 = t*(1-f)/f（done >= 1）
  // 都有：(1-f)*R1 + f*R2；只有 R1：R1；没有 L：done >= 3 且 f >= 0.05 时 R2，否则 null；collected 未知或 t 为 null：null
export function remainingText(s: number | null): string
  // null → ''；< 10 → '快好了'；< 60 → `约还要 ${Math.round(s/10)*10} 秒`；否则 `约还要 ${Math.round(s/60)} 分`
export function percentText(p: { done: number; collected: number | null }): string  // collected 已知时 '37%'，否则 ''
```
  `runScopeView` 对 `kind: 'cli'` 返回 `{ kind: 'cli', label: '命令行', title: '' }`；`runFitsLine` 对命令行的部分运行返回 true（它可能走过任何一条线）。运行列表里 `summary.via === 'cli'` 的全量运行标"命令行（全量）"。
- Produces（`elapsed.ts`）：`useRemaining(): ComputedRef<string>`——每秒走一次：用最近一次查到的 `testing_seconds` 加本机走过的秒数作 t，代入 `estimateRemaining`。
- 显示：顶栏 `{what} · {percent} · {remaining}`（缺哪段省哪段），`title`：`已跑完 {done} / {collected} 个，已用 {elapsed}；{remaining}（按上次{全量|这条线}的用时 {L} 和这次的速度估算）`，没有 L 时括号里写"按这次的速度估算"；右栏 `{what}… 已用 {elapsed} · {remaining}`。阶段不是 testing 时不显示后两段。
- 侧栏：`state === 'none'` 显示空心小圈，`stale` 显示琥珀色小圈；`title` 分别是 `没有测试走过（按{basis}）`、`改过之后没再跑过测试（最近一次走过它的是运行 #{last_run}）`。没有 test-state（旧后端 404）时不显示。
- `busy_with === 'cli_tests'` 时顶栏按钮的提示和灰掉的原因写 `命令行正在跑这个项目的测试`。
- RunPanel 选中部分运行时，"没走到的结局"下面加 `另有 {elsewhere} 个由别的测试走到`（为 0 不写）。

- [ ] **Step 1: 写测试**
```ts
test('estimateRemaining', () => {
  expect(estimateRemaining({ done: 0, collected: 100 }, 5, 300)).toBe(295)
  expect(estimateRemaining({ done: 50, collected: 100 }, 100, 300)).toBeCloseTo(0.5 * Math.max(150, 200) + 0.5 * 100)
  expect(estimateRemaining({ done: 2, collected: 100 }, 10, null)).toBeNull()
  expect(estimateRemaining({ done: 10, collected: 100 }, 10, null)).toBeCloseTo(90)
  expect(estimateRemaining({ done: 10, collected: null }, 10, 300)).toBeNull()
})
test('remainingText', () => { expect(remainingText(5)).toBe('快好了'); expect(remainingText(44)).toBe('约还要 40 秒'); expect(remainingText(185)).toBe('约还要 3 分'); expect(remainingText(null)).toBe('') })
test('referenceSeconds picks the last finished run of the same kind', ...)
test('runScopeView labels cli runs', ...)
test('parse running keeps testing_seconds, test-state, busy_with, elsewhere', ...)  // api.test.ts，旧后端没有这些字段时给 null / 0
```
- [ ] **Step 2: 跑测试确认失败** — Run: `cd web && npx vitest run`，Expected: FAIL
- [ ] **Step 3: 实现**（按接口）
- [ ] **Step 4: 跑测试并构建** — Run: `cd web && npx vitest run && npm run build`，Expected: 全过、构建成功

### Task 13: 收尾：预算、全量检查、真实界面

**Files:**
- 可能 Modify: `server/src/pystepmap_server/testflows.py`、`store.py`、`merged.py`（只在预算超了时，见 Step 2）

- [ ] **Step 1: 量合起来看的耗时（只读用户的数据）**

```bash
uv run python - <<'EOF'
import time
from pathlib import Path
from pystepmap.model import from_json
from pystepmap_server.store import Store
from pystepmap_server.shared import uncovered_of
from pystepmap_server.merged import merged_view
s = Store(Path.home() / ".pystepmap" / "pystepmap.db")
p = next(x for x in s.list_projects() if x["name"] == "<真实项目>")
a = s.latest_analysis(p["id"]); g = from_json(s.graph_json(a["id"]))
t = time.monotonic()
v = merged_view(s, p["id"], a["id"], g, Path(p["root"]), lambda rid: uncovered_of(s, p["id"], rid, a["id"], g))
v and v.states()
print(round(time.monotonic() - t, 2), "秒")
EOF
```
Expected: 不超过 1 秒（`list_flows` 的预算）；命令行的汇总另外要读图、解析，再加 `summary_lines` 一起量，不超过 2 秒。

- [ ] **Step 2: 超了才做**：存库时在 `summary["covered"]` 里预先放"函数 sid → [运行时的样子, 走到的结局节点 sid…]"，`merged_view` 优先用它、没有时退回解路径（spec 一第 5 节"快"允许改结构；这里放在 summary_json 里，不升库版本）。为它加测试：有预先算好的和没有的两种运行合起来，结果和全部解路径一样。

- [ ] **Step 3: 全量检查**

Run: `uv run pytest -q`（后台）；`uv run ruff check .`；`uv run pystepmap check . --files server/src/pystepmap_server/testflows.py`；`cd web && npx vitest run && npm run build`
Expected: 全过

- [ ] **Step 4: 真实试一遍（临时数据目录，不碰用户的真实项目）**

```bash
export PYSTEPMAP_HOME=$(mktemp -d ~/tmp-psm-XXXX)   # 放在自己主目录下
uv run pystepmap serve --no-open --port 5193 &        # 另起一个服务
curl -s -X POST localhost:5193/api/projects -H 'content-type: application/json' -d "{\"root\": \"$PWD/examples/transfer\"}"
cd examples/transfer && ../../.venv/bin/pystepmap test -- ../../.venv/bin/python -m pytest tests -q; echo "exit $?"
```
Expected: pytest 原样输出、`pystepmap：记下全量运行 #1（9 个用例，全部通过）…`、`exit 0`；平台 5193 上运行列表里有这次、标"命令行"；侧栏标记、顶栏剩余时间用 chrome-headless-shell 截图看一眼。用完停服务、删临时目录。
