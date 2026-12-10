# 已归档的需求：后来被哪个变更改掉了 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 已归档的需求找出之后第一个动过同一条功能线的已归档变更（改过 / 删掉了），改过的和下一版设计比、不再和现在的代码比；每条线只有最新一版和代码对照；"删掉一条功能线"有固定写法，删除块本身能核对删干净没有。

**Architecture:** 全部判断在 core 的 `requirements.py`：读 OpenSpec 时认出删除块和旧写法的 `（删除）` 标题，`load_requirements` 最后按"日期 → git 第一次提交时间 → 分不清"排出已归档变更的先后，给每条已归档的需求填 `later`（下一版、最新一版、两版设计的差异）。平台后端、MCP、命令行只是把 `later` 换成各自的说法；界面按 `later` 换列表标记、结论、差异一节、画布标记和变灰。

**Tech Stack:** Python 3.12（标准库、`subprocess` 调 git，pytest，ruff）；Vue 3 + TypeScript，Vue Flow，naive-ui，vitest。

**Spec:** `docs/superpowers/specs/2026-12-10-archived-successor-design.md`（先读完第 2、3、5、6 节）。

## Global Constraints

- **不要提交**。仓库主人的规矩：直接在 main 上改，提交等主人开口。每个任务最后一步是"跑测试确认"。
- 跑命令前先补 PATH：`export PATH=/opt/homebrew/bin:$HOME/.local/share/mise/installs/node/22/bin:$PATH`。
- Python：`uv run pytest -q <文件>`（只跑相关文件；全量约 2 分钟，放后台）；`uv run ruff check .` 必须全通过。
- 前端：`web/` 下 `npx vitest run <文件>`；最后 `npm run build`（含 `vue-tsc` 类型检查）。
- core 只用标准库；调 git 只读（`git log`），带超时，任何失败都当"git 不可用"，不报错、不挡读需求。
- 已归档的不一致仍然**不影响** `pystepmap requirements` 的退出码。
- 不在 `.pystepmap/requirements/`（自己的需求）上做任何新东西：删除块、`later` 只对 OpenSpec 的。
- 代码注释、界面文字、测试名用中文，照仓库现有写法。界面、MCP、命令行的固定说法（逐字）：
  - `ARCHIVED_DRIFT = "最后一次设计之后代码又变了：可能是代码要改，也可能是后来的变更改了标题、没有重画设计"`
  - `ARCHIVED_GONE = "现在的代码里没有这条功能线了，归档里查不到是哪个变更删的或改了名"`
  - 删除块没删干净：`功能线「X」代码里还在（这个变更要删掉它）`；对上不止一条：`功能线「X」对上不止一条，没法核对删没删`
  - 分不清先后：`同一天归档的 X 也写了这条线，分不清哪个在后`；进行中也在改：`进行中的变更 X 也在改这条线`
- 变更在文字里的写法（`change_label`）：`archive/2026-12-10-rework-service-keys` → `rework-service-keys（2026-12-10）`；`specs/api-keys` 照原样；没有日期的归档目录写目录名。

## Review Focus

1. **归档目录是 `git mv` 从 `openspec/changes/<名>` 搬进来的**：git 默认的改名识别会把它记成 R 而不是 A，第一次提交时间就丢了。必须 `--no-renames`。→ 任务 2 的 git 测试里有一个"先提交在 changes/ 下、再 git mv 进 archive/ 再提交"的用例。
2. **项目目录是 git 仓库的子目录**（cube 不是，但别的项目可能是）：`git log --name-only` 默认给的是相对仓库根的路径。必须 `--relative` 且 `cwd=root`。→ 任务 2 加一个"项目在仓库的子目录里"的用例。
3. **后来那一版 flow 块读不懂**：仍然算"改过"，`later.differences` 为空、`notes` 写"那一版读不懂，比不了"，界面不崩。→ 任务 2。
4. **旧版后端（没有 `later`、`deletes` 这些键）**：前端补成 `null` / `false` / `[]`，照现在的样子显示。→ 任务 5。
5. **删除块所在的需求点开后画布**：没有设计图（`design_line` 为 null），不能落进"这条需求读不懂"的提示。→ 任务 5（`reqCanvasNote` 的测试），任务 6 接上。

---

### Task 1: 删除块和 `（删除）` 标题

**Files:**
- Modify: `core/src/pystepmap/requirements.py`（`Requirement`、`Comparison`、`load_openspec`、`find_line`、`compare`、模块说明）
- Test: `core/tests/test_requirements.py`

**Interfaces:**
- Produces：
  - `Requirement.deletes: bool = False`（OpenSpec 的删除块）
  - `Comparison.deletes: bool = False`；`Comparison.matches` 改成 `(bool(self.line_sid) or self.deletes) and not self.differences`
  - `Difference.kind` 多一种 `"not_deleted"`
  - `def deletion_headings(text: str) -> list[str]`：Markdown 里代码围栏之外、以 `（删除）` / `(删除)` 结尾的标题，返回去掉这个后缀、去掉首尾空白的标题文字（"### 把 Key 转为服务 Key（删除）" → "把 Key 转为服务 Key"）
  - `def _line_candidates(graph: ProjectGraph, name: str) -> list`：`find_line` 拆出来的"按 sid、标题、限定名依次找，第一种有命中的那一组"；`find_line` 改成"恰好一条时返回它，否则 None"，行为不变
  - `def change_of(r: Requirement) -> str`：编号去掉末尾的 `#\d+`（`archive/2026-12-10-service-keys#2` → `archive/2026-12-10-service-keys`）

- [ ] **Step 1: 写失败的测试**

```python
def test_a_deletion_block_is_a_requirement_that_checks_the_line_is_gone(tmp_path, shipped, graph):
    root = openspec_project(tmp_path, shipped, "## 账户转账（删除）\n\n```flow\n功能线：账户转账\n删除\n```\n\n"
                            "```flow\n功能线：早就没有的线\n（删除）\n```\n\n```flow\n功能线：账户转账\n删除\n步骤：参数校验\n```\n")
    _, gone, nothing, mixed = rq.load_requirements(root)
    assert (gone.deletes, gone.items, gone.errors) == (True, [], [])
    cmp = rq.compare(gone, graph)
    assert not cmp.matches and [d.kind for d in cmp.differences] == ["not_deleted"]
    assert cmp.differences[0].text == "功能线「账户转账」代码里还在（这个变更要删掉它）"
    assert nothing.deletes and rq.compare(nothing, analyze_project(root)).matches
    assert not mixed.deletes and any("删除" in e for e in mixed.errors)


def test_deletion_headings_are_read_outside_code_fences():
    text = "### 把 Key 转为服务 Key（删除）\n```text\n# 围栏里（删除）\n```\n## 吊销 Key (删除)\n## 删除分组\n"
    assert rq.deletion_headings(text) == ["把 Key 转为服务 Key", "吊销 Key"]


def test_a_deletion_block_with_two_matching_lines_cannot_be_checked(tmp_path):
    # 两个 @workflow(title="订单退款")：对上不止一条，不算删掉了
    ...
    assert [d.text for d in cmp.differences] == ["功能线「订单退款」对上不止一条，没法核对删没删"] and not cmp.matches
```

第三个测试用 `REFUND` 写两个文件（`a.py`、`b.py`，标题都是"订单退款"）、`openspec/changes/drop/design.md` 里一个删除块。

- [ ] **Step 2: 跑测试，确认失败**

Run: `uv run pytest -q core/tests/test_requirements.py -k "deletion"`
Expected: FAIL（`Requirement` 没有 `deletes`、`deletion_headings` 不存在）

- [ ] **Step 3: 实现**

- `load_openspec`：块里 `功能线：` 之后的非空行只有一行、且匹配 `^[（(]?\s*删除\s*[）)]?\s*[：:]?$` → `deletes=True`、`items=[]`、不调 `parse_flow`。`删除` 和别的节点混写 → `errors` 加一条"删除块里只能有一行「删除」，不能和步骤、判断写在一起"。标题照现在的规则拼出来之后，删除块的标题末尾加 `（删除）`（小节标题本来就以它结尾时不重复加）。
- `compare`：`req.deletes` 时不看设计，`hits = _line_candidates(graph, req.line)`：0 条 → 没有差异、`deletes=True`；1 条 → 一处 `not_deleted`（`node` 写那条线的 sid）；多条 → 一处 `not_deleted`，文字见 Global Constraints。
- `reachable_status`：删除块照普通需求处理（对得上 → 已实现）。
- 模块说明里补删除块的写法和对照规则。

- [ ] **Step 4: 跑测试，确认通过**

Run: `uv run pytest -q core/tests/test_requirements.py`
Expected: 全部 PASS（原有的测试一个不变）

---

### Task 2: 已归档变更的先后和 `later`

**Files:**
- Modify: `core/src/pystepmap/requirements.py`
- Test: `core/tests/test_requirements.py`

**Interfaces:**
- Consumes：任务 1 的 `deletes`、`deletion_headings`、`change_of`。
- Produces：
  ```python
  @dataclass
  class Version:
      change: str                # 编号前缀：archive/<目录名> 或 specs/<能力>
      kind: str                  # "changed" | "deleted"
      req: Requirement | None    # 那一版（flow 块或删除块）；只有"（删除）"标题时 None
      file: str                  # 那一版所在的文件（相对项目根）

  @dataclass
  class Later:
      next: Version              # 之后第一个动过这条线的
      latest: Version | None     # 这条线最后一版；和 next 是同一个、或者最后几版分不清先后时 None
      differences: list[Difference]  # next 改过且两版都读得懂时：later_removed / later_added / later_kind
      notes: list[str]
  ```
  - `Requirement.later: Later | None = None`；`Requirement.unordered: list[str]`（同一天、分不清先后、也写了这条线的变更，`change_label` 写法）；`Requirement.also_changing: list[str]`（进行中的变更里也写了这条线的变更名）——两个列表都 `field(default_factory=list)`，只填在已归档的需求上。
  - `ARCHIVED_DRIFT`、`ARCHIVED_GONE`（逐字见 Global Constraints）。
  - `def archive_times(root: Path) -> dict[str, float] | None`：归档目录名 → 第一次进 git 的提交时间（unix 秒）；不在字典里的目录 = 还没提交；git 跑不了 / 不是仓库时 None。
  - `def change_label(change: str) -> str`
  - `def design_differences(old: list[Item], new: list[Item]) -> list[Difference]`
  - `def later_text(r: Requirement) -> str`：一句话，例如 `后来在 rework-service-keys（2026-12-10）里删掉了`、`后来在 b（2026-01-02）里改过，再后来在 c（2026-01-03）里删掉了`、`后来在 b（2026-01-02）里改过；最新的一版在 c（2026-01-03）`。没有 `later` 时空串。
  - `load_requirements` 最后调 `_link_later(root, reqs)`（`load_openspec` 不调，原有测试不变）。

- [ ] **Step 1: 写失败的测试**

```python
def test_an_archived_design_points_at_the_change_that_changed_or_deleted_its_line_later(tmp_path):
    # 不在 git 里，日期各不相同：a(01-01) 订单退款 → b(01-02) 改过（去掉"提交人工审核"、加"通知用户"、"退款失败"改成跳过）
    # → c(01-03) 只有"### 订单退款（删除）"小节标题（另有一块别的线）
    ...
    a, b = by_id["archive/2026-01-01-a"], by_id["archive/2026-01-02-b"]
    assert (a.later.next.change, a.later.next.kind, a.later.next.req is b) == ("archive/2026-01-02-b", "changed", True)
    assert (a.later.latest.change, a.later.latest.kind, a.later.latest.req) == ("archive/2026-01-03-c", "deleted", None)
    assert [(d.kind, d.title) for d in a.later.differences] == [
        ("later_removed", "提交人工审核"), ("later_added", "通知用户"), ("later_kind", "退款失败")]
    assert rq.later_text(a) == "后来在 b（2026-01-02）里改过，再后来在 c（2026-01-03）里删掉了"
    assert (b.later.next.kind, b.later.latest) == ("deleted", None) and rq.later_text(b) == "后来在 c（2026-01-03）里删掉了"


def test_mentions_in_prose_are_not_later_changes_and_in_progress_changes_only_add_a_note(tmp_path):
    # 后来的归档变更正文里写了"订单退款"（没有 flow 块、没有（删除）标题）；进行中的 add-vip 也写了订单退款
    assert latest.later is None and latest.also_changing == ["add-vip"]


def test_a_flow_block_in_specs_is_newer_than_every_archived_change(tmp_path):
    assert old.later.next.change == "specs/refund" and spec.later is None


def test_two_versions_with_the_same_nodes_or_an_unreadable_later_one_say_so(tmp_path):
    assert same.later.differences == [] and "节点没有变化" in same.later.notes[0]
    assert broken_next.later.differences == [] and "读不懂" in broken_next.later.notes[0]


def test_same_day_changes_are_ordered_by_first_commit_and_unordered_when_git_cannot_tell(tmp_path):
    # git 仓库（git -c user.name=t -c user.email=t@t，GIT_AUTHOR_DATE / GIT_COMMITTER_DATE 定死时间）：
    # 1. archive/2026-01-01-zeta 先提交（T1），archive/2026-01-01-alpha 后提交（T2）→ alpha 在 zeta 之后（和目录名顺序相反）
    # 2. 先提交在 openspec/changes/mu/ 下，再 git mv 到 archive/2026-01-01-mu 提交（T3）→ mu 的时间是 T3
    # 3. archive/2026-01-01-beta 不提交 → 最新
    # 4. archive/2026-01-01-p 和 archive/2026-01-01-q 在同一个提交里 → 互相 unordered，都没有 later
    assert zeta.later.next.change == "archive/2026-01-01-alpha"
    assert p.later is None and q.later is None and p.unordered == ["q（2026-01-01）"] and q.unordered == ["p（2026-01-01）"]
    assert rq.archive_times(tmp_path / "not-a-repo") is None


def test_archive_times_work_when_the_project_is_a_subdirectory_of_the_repository(tmp_path):
    assert set(rq.archive_times(repo / "svc")) == {"2026-01-01-a"}
```

`design_differences` 的单测并进第一个测试；`latest` 在"最后几版分不清先后"时为 None 的情况并进 git 测试的第 4 种（p、q 之前再放一个更早的版本，它的 `later.latest is None`）。

- [ ] **Step 2: 跑测试，确认失败**

Run: `uv run pytest -q core/tests/test_requirements.py -k "later or archive_times or specs_is_newer or same_nodes"`
Expected: FAIL（`later` 不存在）

- [ ] **Step 3: 实现 `archive_times`**

一次调用：`git log --no-renames --relative --diff-filter=A --format=%x00%ct --name-only -- openspec/changes/archive`，`cwd=root`，`timeout=10`，`capture_output=True`。返回码不是 0、`OSError`、`TimeoutExpired` → None。解析：`\0<时间>` 行设当前时间，其余每行路径取 `openspec/changes/archive/` 后的第一段做目录名，取最小时间。

- [ ] **Step 4: 实现 `_link_later`**

算法（spec 第 3 节、第 6 节"几种边上的情况"）：
1. 版本的来源：已归档的需求（有功能线的，读不懂的也算）、`specs/` 下的需求、已归档变更目录里每个 Markdown 的 `deletion_headings`（`_openspec_files` 里前缀以 `archive/` 开头的）。同一个变更、同一条线（`_norm` 后相等）只留一版：有删除块或 `（删除）` 标题的算删除；不然取最后一块 flow 块。
2. 先后键：`archive/<目录>` → `(0, 日期 或 "", t)`，其中 `t = times.get(目录, inf)`，`times is None` 时 `t = 0.0`；`specs/<能力>` → `(1, "", 0.0)`。
3. 每条线的版本按键排好。对每条已归档的需求 R（它所在变更的那一版的键 k）：键等于 k 的其他变更 → `R.unordered`；键大于 k 的里面最小的 → `next`（最小键有几个时取变更名最小的那个）；键最大的版本唯一、且不是 `next` → `latest`；进行中的变更（不是 `archive/`、不是 `specs/`）里写了同一条线 → `R.also_changing`（只在 R 没有 `later` 时填）。
4. `next` 改过、两版都读得懂：`differences = design_differences(R.items, next.req.items)`；为空时 notes 写"后来在 X 重画过，节点没有变化（走向的变化这里不比）"。后一版读不懂：notes 写"后来在 X 改过，那一版读不懂，比不了"。

模块说明（文件开头的 docstring）补一段：已归档的需求怎么找"后来"、先后怎么排、分不清时怎么说。

`design_differences`：按 `(kind, _norm(title))` 配对，每个键只报一次，顺序是旧版里的先后，再是新版里的先后：旧有新无 → `later_removed`（`{类型}「{标题}」后来去掉了`）；新有旧无 → `later_added`（`后来加了{类型}「{标题}」`）；两边都有的结局分类不同 → `later_kind`（`结局「{标题}」后来改成了{新分类}（原来是{旧分类}）`）。

- [ ] **Step 5: 跑测试，确认通过**

Run: `uv run pytest -q core/tests/test_requirements.py && uv run ruff check core`
Expected: 全部 PASS，ruff 无报错

---

### Task 3: 命令行和 MCP 的说法

**Files:**
- Modify: `core/src/pystepmap/cli.py`（`_cmd_requirements` 附近，约 300–330 行）
- Modify: `server/src/pystepmap_server/mcp_tools.py`（`list_requirements`、`_requirement_text`、`_verdict` 旁边；`OPENSPEC_HOW`）
- Modify: `server/src/pystepmap_server/mcp_server.py`（`_OPENSPEC_REQUIREMENTS`）
- Test: `core/tests/test_requirements.py`（改 `test_openspec_archived_changes_are_listed_last…` 的最后一行断言）、`server/tests/test_mcp_tools.py`

**Interfaces:**
- Consumes：任务 2 的 `later`、`later_text`、`unordered`、`also_changing`、`ARCHIVED_DRIFT`、`ARCHIVED_GONE`、`change_label`；任务 1 的 `deletes`。

- [ ] **Step 1: 写失败的测试**

```python
def test_archived_requirements_say_which_later_change_changed_or_deleted_them(example):
    # 在 example 的副本里放：archive/2026-01-01-a（账户转账，删掉一步）→ archive/2026-01-02-b（账户转账，原样）
    # → archive/2026-01-03-c（### 别的线（删除））；archive/2026-01-01-gone（功能线：没有的线）
    t, root, _ = example
    out = t.list_requirements()
    assert "已归档的变更里的 3 条（被后来的变更改过、删掉的只说是哪个变更；每条线最新的一版和现在的代码对照）：" in out
    assert "    后来在 b（2026-01-02）里改过（get_requirement archive/2026-01-02-b 看那一版）" in out
    assert f"    {rq.ARCHIVED_GONE}" in out
    one = t.get_requirement(requirement="archive/2026-01-01-a")
    assert "状态：已归档（OpenSpec 归档的变更）" in one and "后来：后来在 b（2026-01-02）里改过" in one
    assert "后来加了步骤" in one and "对照：" not in one and "测试走到" not in one


def test_the_newest_archived_version_that_drifted_tells_the_ai_not_to_fix_it_alone(example):
    assert f"注意：{rq.ARCHIVED_DRIFT}。把不一致告诉用户，由用户定，不要自己去改代码或改归档文件。" in one


def test_a_deletion_block_is_checked_by_get_requirement(example):
    assert "功能线「账户转账」代码里还在（这个变更要删掉它）" in t.get_requirement(requirement="drop-transfer")
```

命令行：现有测试最后一行改成断言 `f"（已归档的最新一版：{rq.ARCHIVED_DRIFT}；不影响退出码）"` 在输出里（那个测试里归档的功能线图上找不到，再断言 `rq.ARCHIVED_GONE` 在输出里，`"还没有实现"` 不在这条需求的输出里）。

- [ ] **Step 2: 跑测试，确认失败**

Run: `uv run pytest -q server/tests/test_mcp_tools.py -k "archived or deletion_block"`，再 `uv run pytest -q core/tests/test_requirements.py -k archived`
Expected: FAIL

- [ ] **Step 3: 实现**

- `list_requirements`：已归档那一组的标题换成测试里的那句。有 `later` 的一行写 `later_text(r)`，`next.kind == "changed"` 且 `next.req` 有编号时后面接 `（get_requirement <编号> 看那一版）`，不调 `compare`。没有 `later` 的已归档需求：找不到功能线 → `ARCHIVED_GONE`；有不一致 → `_verdict(cmp) + "——" + ARCHIVED_DRIFT`。
- `_requirement_text`：已归档的状态写 `已归档（OpenSpec 归档的变更）`。有 `later`：写 `后来：{later_text}`、差异逐条 `- 文字`（带"在图上"不需要）、notes、`next` / `latest` 有编号时 `那一版：get_requirement <编号>`；不写对照、不写测试覆盖、不写"按现在的对照结果"。没有 `later` 的已归档：找不到功能线时对照写 `ARCHIVED_GONE`；有不一致时多一行"注意：…"（逐字见测试）。`unordered`、`also_changing` 各一行（逐字见 Global Constraints）。删除块：不画图的地址（`_picture` 跳过），对照写"功能线「X」代码里已经没有了，删干净了"或差异原文。
- 命令行：有 `later` → 打印 `  {later_text}`，不对照；删除块对得上打印 `  删掉功能线「X」：代码里已经没有了`；已归档的最新一版不一致时打印 `  （已归档的最新一版：{ARCHIVED_DRIFT}；不影响退出码）`，找不到功能线时打印 `  {ARCHIVED_GONE}`（不再打印"设计的 N 个节点都还没有实现"）。
- `OPENSPEC_HOW`、`_OPENSPEC_REQUIREMENTS` 各加一句：删掉一条功能线时写只有两行的 flow 块（`功能线：<标题>` 和 `删除`）；改了带标记的流程代码，哪怕只改了某个步骤的内容或标题，也把受影响的每条功能线整条重画一块。

- [ ] **Step 4: 跑测试，确认通过**

Run: `uv run pytest -q server/tests/test_mcp_tools.py core/tests/test_requirements.py && uv run ruff check .`
Expected: 全部 PASS

---

### Task 4: 平台后端给出 `later`、`deletes`

**Files:**
- Modify: `server/src/pystepmap_server/requirements_view.py`
- Modify: `server/src/pystepmap_server/api.py`（顶部接口说明那一行补一句）
- Test: `server/tests/test_api.py`

**Interfaces:**
- Consumes：任务 1、2 的字段。
- Produces（每条需求多的键）：
  ```text
  "deletes": bool,
  "unordered": [str], "also_changing": [str],
  "later": null | {
    "next":   {"change": str, "label": change_label, "kind": "changed"|"deleted", "id": str|null, "file": str},
    "latest": 同上 | null,
    "text": later_text(r),
    "differences": [{"kind", "text", "type", "title", "node": "", "design_nodes": [...]}],
    "notes": [str]}
  ```
  版本的 `id`：那一版需求的编号；只有 `（删除）` 标题时取同一个变更里第一条需求的编号；都没有时 null。`design_nodes`：`later_removed`、`later_kind` 照现在 `missing` 的办法从这一版的节点算；`later_added` 为空列表。有 `later` 时 `comparison` 为 null、`reachable_status` 等于 `status`。

- [ ] **Step 1: 写失败的测试**

```python
def test_requirements_endpoint_says_which_later_change_changed_an_archived_design(client, example):
    # example 的副本里放 archive/2026-01-01-a（账户转账，多写一步"风控打分"）、archive/2026-01-02-b（账户转账，原样）、
    # openspec/changes/drop/design.md 里一个删除块（功能线：账户转账）
    old, new, drop = ...
    assert old["comparison"] is None and old["reachable_status"] == "已归档"
    assert (old["later"]["next"]["change"], old["later"]["next"]["kind"], old["later"]["next"]["id"]) == (
        "archive/2026-01-02-b", "changed", "archive/2026-01-02-b")
    [d] = old["later"]["differences"]
    assert (d["kind"], d["title"]) == ("later_removed", "风控打分") and d["design_nodes"][0].startswith("step:L")
    assert new["later"] is None and new["comparison"]["matches"] is True
    assert drop["deletes"] is True and drop["design_line"] is None and drop["comparison"]["differences"][0]["kind"] == "not_deleted"
```

- [ ] **Step 2: 跑测试，确认失败**

Run: `uv run pytest -q server/tests/test_api.py -k later_change`
Expected: FAIL（KeyError `later`）

- [ ] **Step 3: 实现**（照上面的形状；`_coverage` 不动）

- [ ] **Step 4: 跑测试，确认通过**

Run: `uv run pytest -q server/tests/test_api.py -k requirements && uv run ruff check server`
Expected: PASS

---

### Task 5: 前端的数据和纯函数

**Files:**
- Modify: `web/src/api.ts`（类型、`REQ_DIFF_KINDS`、`parseRequirement`）
- Modify: `web/src/requirements.ts`
- Test: `web/src/requirements.test.ts`

**Interfaces:**
- Consumes：任务 4 的 JSON。
- Produces：
  - `api.ts`：`ReqDiffKind` 加 `'not_deleted' | 'later_removed' | 'later_added' | 'later_kind'`；
    ```ts
    export interface ReqVersion { change: string; label: string; kind: 'changed' | 'deleted'; id: string | null; file: string }
    export interface ReqLater { next: ReqVersion; latest: ReqVersion | null; text: string; differences: ReqDifference[]; notes: string[] }
    // Requirement 加：deletes: boolean; later: ReqLater | null; unordered: string[]; also_changing: string[]
    ```
    旧版后端没有这些键：`false` / `null` / `[]`。
  - `requirements.ts`：
    - `ReqListMark.tone` 加 `'muted'`；`ReqVerdict.tone` 加 `'muted'`
    - `export const ARCHIVED_DRIFT`、`ARCHIVED_GONE`（和 core 逐字一样）
    - `export function changeName(change: string): string`：去掉 `archive/` 和开头的日期（`archive/2026-12-10-rework-service-keys` → `rework-service-keys`）
    - `ReqMarkKind` 加 `'later_removed' | 'later_kind'`；`REQ_MARK_LABEL` 加 `later_removed: '后来去掉了'`、`later_kind: '后来改了分类'`；`MARK_ORDER` 依次 missing、kind、order、later_removed、later_kind
    - `REQ_DIFF_NAME` 加 `not_deleted: '还在'`、`later_removed: '去掉了'`、`later_added: '加了'`、`later_kind: '分类'`
    - `export function reqDimmed(r: Requirement | null): boolean`：`later.next.kind === 'deleted'`，或者已归档、没有 `later`、对照里有 `no_line`
    - `export function laterTarget(reqs: Requirement[], v: ReqVersion | null): Requirement | null`：按 `id` 找（`findReq`），找不到 null
    - `export function reqCanvasNote(r: Requirement | null, graph: ProjectGraph | null): 'deletes' | 'unreadable' | null`：删除块 → `'deletes'`（先判断它）；设计图里没有这条需求（`designLineSid` 为 null）→ `'unreadable'`；别的 null。`CanvasStatus.vue` 改用它

- [ ] **Step 1: 写失败的测试**（在 `requirements.test.ts` 里用 `{ ...noLine, archived: true, later: …, comparison: null }` 这样手拼）

```ts
describe('已归档：后来被哪个变更改掉了', () => {
  it('列表：删掉的、改过的灰色写变更名；最新一版找不到功能线写"代码里没有了"（琥珀）；删除块还在时"代码里还在"', () => {
    expect(listMark(deleted)).toEqual({ text: '已在 rework-service-keys 删除', tone: 'muted', tip: deleted.later!.text })
    expect(listMark(changed)?.text).toBe('rework-service-keys 改过')
    expect(listMark(archivedNoLine)).toMatchObject({ text: '代码里没有了', tone: 'warn', tip: ARCHIVED_GONE })
    expect(listMark(dropBlock)?.text).toBe('代码里还在')
  })
  it('结论：有后来的用那一句（灰）；最新一版不一致时带 ARCHIVED_DRIFT；删除块删干净了是绿', () => {
    expect(reqVerdict(deleted)).toEqual({ tone: 'muted', text: deleted.later!.text })
    expect(reqVerdict(archivedDrift).text).toBe(`和实现有 2 处不一致：${ARCHIVED_DRIFT}`)
  })
  it('差异列表换成后来的变化；画布只标后来去掉的、改了分类的；删掉的和找不到功能线的整张变灰、不标', () => {
    expect(reqDiffRows(changed).map((d) => d.name)).toEqual(['去掉了', '加了', '分类'])
    expect([...reqViewMarks(designView(changed), changed).nodes.values()].map((m) => m.label)).toEqual(['后来去掉了', '后来改了分类'])
    expect(reqViewMarks(designView(archivedNoLine), archivedNoLine).nodes.size).toBe(0)
    expect([reqDimmed(deleted), reqDimmed(archivedNoLine), reqDimmed(changed), reqDimmed(noLine)]).toEqual([true, true, false, false])
  })
  it('画布上的提示：删除块没有设计图也不算读不懂；读不懂的照旧', () => {
    expect(reqCanvasNote({ ...dropBlock, design_line: null }, graph)).toBe('deletes')
    expect(reqCanvasNote(bad, graph)).toBe('unreadable')
    expect(reqCanvasNote(ok, graph)).toBeNull()
  })
  it('旧版后端没有 later、deletes：照原来显示', () => { /* parseRequirements 读不带这些键的 JSON */ })
})
```

`changed` 的 `later.differences` 的 `design_nodes` 用 fixture 里 `diff`（R002）设计图上真实存在的两个节点 sid。

- [ ] **Step 2: 跑测试，确认失败**

Run: `cd web && npx vitest run src/requirements.test.ts`
Expected: FAIL

- [ ] **Step 3: 实现**

判断顺序（`listMark`、`reqVerdict` 一样）：读不懂 → 有 `later` → 删除块 → 已归档且找不到功能线 → 原来的。`reqDiffRows`：有 `later` 时用 `later.differences`（`impl` 为空串），不然照原来（`no_line` 不列）。`reqViewMarks`：有 `later` 时只取 `later.differences` 里的 `later_removed`、`later_kind`；`reqDimmed` 为真时返回空。

- [ ] **Step 4: 跑测试，确认通过**

Run: `cd web && npx vitest run src/requirements.test.ts src/state.test.ts`
Expected: PASS

---

### Task 6: 界面：右栏、列表、画布

**Files:**
- Modify: `web/src/components/RequirementPanel.vue`
- Modify: `web/src/components/RequirementRow.vue`（不用改模板时只改样式）
- Modify: `web/src/components/CanvasStatus.vue`（新状态 `'req-deletes'`）
- Modify: `web/src/components/FlowCanvas.vue`（`.canvas-wrap` 加 `req-dim` 类；`miniReqStroke` 认新的两种标记）
- Modify: `web/src/state.ts`（`export const reqDim = computed(() => reqMode.value && reqDimmed(currentReq.value))`）
- Modify: `web/src/styles/app.css`（`.rq-mark.rq-muted`、`.rq-verdict.rq-v-muted`、`.rq-kind.k-later_*`、`.rq-kind.k-not_deleted`）
- Modify: `web/src/styles/canvas.css`（`.fm-leaf.req-later_removed`、`.req-later_kind`：同现有虚线框的样子，颜色 `var(--muted)`；`.canvas-wrap.req-dim .vue-flow__nodes, .canvas-wrap.req-dim .vue-flow__edges { opacity: 0.4; filter: grayscale(1) }`）

**Interfaces:**
- Consumes：任务 5 的 `reqDimmed`、`laterTarget`、`changeName`、新的 tone 和标记；`state.ts` 已有的 `selectRequirement(key)`、`requirements`。

- [ ] **Step 1: 右栏**

结论下面：有 `later` 时一行按钮——`next.kind === 'deleted'` 写"打开那个变更"，改过写"看那一版"，`laterTarget` 找得到时可点（`selectRequirement(reqKeyOf(target))`），找不到时只显示 `next.file`；有 `latest` 时再一个"看最新一版"。"不一致的地方"一节有 `later` 时标题换成"后来的变化"。`later.notes`、`unordered`、`also_changing` 并进"备注"一节（文字见 Global Constraints）。

- [ ] **Step 2: 画布**

`CanvasStatus`：按 `reqCanvasNote` 的结果，`'deletes'` 时显示新状态 `'req-deletes'`：标题"这个变更删掉功能线「X」"，下面一句是 `reqVerdict` 的文字。`FlowCanvas`：`reqDim` 为真时 `.canvas-wrap` 加 `req-dim`；小地图上新两种标记描 `C.muted`。

- [ ] **Step 3: 类型检查和打包**

Run: `cd web && npx vitest run && npm run build`
Expected: 测试全 PASS，build 成功（`vue-tsc` 无报错）

- [ ] **Step 4: 在 cube 上看真实界面**

用户的平台开在 `http://127.0.0.1:5179`，build 之后刷新就是新界面（`pystepmap serve` 读 `web/dist`）。用 `chrome-headless-shell --headless --virtual-time-budget=20000 --screenshot=<scratchpad>/x.png --window-size=1800,1100 '<地址>'` 截这三条，逐条对照 spec 第 7 节：
- `http://127.0.0.1:5179/#/rjxkyc2d/req%3Aarchive%2F2026-12-10-service-keys%232`：结论"后来在 rework-service-keys（2026-12-10）里删掉了"，画布灰、没有红框，列表标灰色"已在 rework-service-keys 删除"
- `http://127.0.0.1:5179/#/rjxkyc2d/req%3Aarchive%2F2026-12-10-service-keys`：结论"…里改过"，"后来的变化"列出"后来加了判断「建的人是成员？」""后来加了步骤「读取这个成员现在的分组」"，画布无标记
- 添加成员的最新一版（`list_requirements` 里找编号）：琥珀色，结论带 `ARCHIVED_DRIFT`

---

### Task 7: 规则片段、skill、文档

**Files:**
- Modify: `kit/openspec/flow-rules.yaml`（design 的第一条规则）
- Modify: `.claude/skills/flow-style/requirements.md`（"项目用 OpenSpec 时"一节第 2、4 条）
- Modify: `docs/platform.md`（约 166–170 行讲 OpenSpec 和已归档的那段）
- Test: `kit/tests/test_openspec.py`

- [ ] **Step 1: 写失败的测试**

```python
def test_design_rule_covers_deleting_a_line_and_redrawing_after_any_flow_code_change():
    design = SNIPPET.read_text(encoding="utf-8").split("  design:", 1)[1].split("\n  tasks:", 1)[0]
    assert "删除" in design and "功能线：" in design and "只有一步的功能线也写" in design
    assert "流程不变时不写这个代码块" not in design
```

- [ ] **Step 2: 跑测试，确认失败**

Run: `uv run pytest -q kit/tests/test_openspec.py`
Expected: FAIL

- [ ] **Step 3: 改文字**

- `flow-rules.yaml` design 第一条：照 cube `openspec/config.yaml` 第 78 行（提交 245851f）的口径重写开头（"只要改了带 pystepkit 标记的流程代码……哪怕走向不变、只是某个步骤读写的内容或标题变了，就把受影响的每条功能线改完之后的整条流程各写成一个 flow 代码块……只有一步的功能线也写……完全没碰流程代码的不写"），末尾加"删掉一条功能线时，写一个只有两行的 flow 块：第一行「功能线：<标题>」，第二行「删除」"。命令写法仍用本仓库现有的（`uv run pystepmap …`），不照抄 cube 的 MCP 写法。
- `requirements.md`：第 2 条加删除块的写法和"动了流程代码就整条重画"；第 4 条末尾"（当时的设计：之后代码再改、和它不一致不算问题）"换成"被后来的变更改过、删掉的会写明是哪个变更；每条线最新的一版和现在的代码对照"。
- `docs/platform.md`：同第 4 条的意思，加删除块的写法和"同一天归档、分不清先后时怎么说"。
- 改完跑 `kit/tests/test_skill.py`（`SKILL_SUBS` 要求某些原文还在）。

- [ ] **Step 4: 跑测试，确认通过**

Run: `uv run pytest -q kit/tests && uv run ruff check .`
Expected: PASS

- [ ] **Step 5: 全量测试**（放后台，约 2 分钟）

Run: `uv run pytest -q`
Expected: 全部 PASS

---

### Task 8: cube 跟上（先问主人）

**Files（在 `/Users/xiaoyin/Desktop/project/cube`）:**
- Modify: `openspec/config.yaml` 第 78 行（design 规则）末尾加删除块那一句
- 重装：`.claude/skills/flow-style/`

- [ ] **Step 1: 问主人**：要在 cube 里做两件事——config.yaml 第 78 行末尾加删除块那一句；运行 `uv run pystepmap kit install /Users/xiaoyin/Desktop/project/cube --local-settings --no-mcp --pre-commit`（先不带 `--yes` 看它列出要写什么，参数照 `.claude/pystepmap-kit.json` 里记的：hook 写在 settings.local.json、mcp 不是自己装的、装过 pre-commit）。主人点头才做，不提交。

- [ ] **Step 2: 核对**

`get_requirement`（MCP，project=cube）读 `archive/2026-12-10-service-keys#2`、`archive/2026-12-10-service-keys`，结果和任务 6 第 4 步的截图一致；`list_requirements` 里已归档那一组的标题是新的那句。
