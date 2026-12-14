# 功能线的整条变化、失败的运行后来怎么样了 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 已归档设计认出正文里写的改名、删除，需求面板能看一条功能线从第一版到现在的整条变化；运行列表说清每次失败后来怎么样了、现在还有哪些测试没过。

**Architecture:** A 部分在 core 的 `requirements.py` 里加正文识别（纯函数）和沿改名走的链，server 的 `requirements_view` 把链（history）和"现在的代码"传给界面，`RequirementPanel` 画一段"这条功能线的变化"。B 部分在 server 新建 `followup.py`（纯函数 + 按运行 id 列表缓存），运行列表接口带上每次运行的 `after` 和 `still_failing`，`RunPanel` 改状态标签、加顶上一行；MCP 各加一行。

**Tech Stack:** Python 3.12 标准库、FastAPI、SQLite；Vue 3 + naive-ui、vitest。

**Spec:** `docs/superpowers/specs/2026-12-14-line-history-design.md`（A）、`docs/superpowers/specs/2026-12-14-failures-followup-design.md`（B）

## Global Constraints

- 文档、测试、注释里不写本机路径和私有项目的名字；例子用转账、退款这类通用名字。
- core 只用标准库；`followup.py`、`merged.py` 不导入 testflows、runner（MCP 进程也用它们；`test_pystepmap_mcp_and_the_analysis_worker_never_load_the_test_runner` 守着）。
- 不改库结构（SCHEMA_VERSION 不变）。
- MCP 服务总说明有长度上限（`len(INSTRUCTIONS) <= 734`、`len(_BASE + _OPENSPEC_REQUIREMENTS) <= 941`）：改名的约定不加进 `_OPENSPEC_REQUIREMENTS`。
- 宁可认不出、不能认错：识别规则拿不准时不下结论。
- 不提交（等主人开口）；每个任务结束跑它的测试，最后跑全部检查。
- 命令：`export PATH=/opt/homebrew/bin:$PATH`；前端 `export PATH="$HOME/.local/share/mise/installs/node/22/bin:$PATH"`，在 `web/` 下。全量 `uv run pytest -q -n auto`。

## Review Focus

1. 正文里**步骤**改名、删步骤（"「订单退款」：唯一的步骤改名为「原路退款并通知」""删掉了步骤「x」"）被当成功能线改名、删除 → 不能认（Task 1 的测试）。
2. 新名字是旧名字的一部分（"按金额自动退款"→"自动退款"），被包住的那次出现也算成了新名字 → 要去掉（Task 1）。
3. 链中间有好几次改名、改过交错，从中间那一版打开时 history 的根、"这一版"的位置、最后的 latest 都要对（Task 2）。
4. 一个测试失败、后来又失败、再后来才通过；收集出错的文件 id（没有 `::`）后来跑通了 → 都要算好了；只跑了别的测试的运行不能把它算好（Task 5）。
5. 旧的运行没有 `tests_json`（None）、运行被清理掉之后缓存要跟着变（Task 5）。

---

### Task 1: core — 认出正文里的改名、删除

**Files:**
- Modify: `core/src/pystepmap/requirements.py`（`Version` 加字段；新函数 `prose_units`、`prose_events`；`_link_later` 里把正文认出来的版本加进 `versions`；模块说明里"正文里只是提到不算"那段改成新规则）
- Test: `core/tests/test_requirements.py`

**Interfaces:**
- Produces:
  - `Version` 加 `to: str = ""`（renamed 时新名字，原样标题）、`evidence: str = ""`（正文原句，去掉列表符号、合并空白）；`kind` 多一种 `"renamed"`（`req` 是新名字那块 flow 的需求）。
  - `prose_units(text: str) -> list[tuple[str, str]]`：代码围栏之外切段，`[(kind, text)]`，kind 是 `"item"`（列表项连同折行续行；缩进的子项各算一段）、`"para"`、`"heading"`。
  - `prose_events(text: str, old: dict[str, str], new: dict[str, str]) -> list[tuple[str, str, str, str]]`：old / new 是 `{_norm(标题): 标题}`；返回 `[("renamed", 旧的 norm, 新的 norm, 原句) | ("deleted", 旧的 norm, "", 原句)]`。规则照 spec A 第 3 节（改名词：改名、更名、重命名、改叫；说删除的词按正则 `(删除|删掉|去掉)了?(一条|这条|整条|几条)?功能线`；被更长的候选名字包住的出现不算）。

- [ ] **Step 1: 写失败的测试**

```python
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
```

- [ ] **Step 2: 跑，看它们失败**

Run: `uv run pytest -q core/tests/test_requirements.py -k "prose or rename or deletions or blocks_win"`
Expected: FAIL（`prose_events` 不存在 / later 为 None）

- [ ] **Step 3: 实现**

`prose_units`、`prose_events` 照 Interfaces；`_link_later` 在读完 flow 块、删除块、"（删除）"小节之后，按已归档变更的先后逐个变更 C：旧名字候选 = 在 C 之前的变更里有版本、C 里没有版本的线；新名字候选 = C 里 kind 为 changed 且 req 不为 None 的线；读 C 目录下每个 .md（`_openspec_files` 里前缀是 C 的），`prose_events` 的结果加成 `Version`（renamed：`req = versions[new][C].req`、`to = 新名字原样标题`；deleted：`req=None`），`file` 是那个 .md。同一个旧名字在 C 里认出不止一件事时不下结论。模块说明把"正文里只是提到不算"改成 spec A 第 3 节的规则一句话。

- [ ] **Step 4: 跑，看它们通过；连同整个文件**

Run: `uv run pytest -q core/tests/test_requirements.py`
Expected: 全过（原有的 `test_mentions_in_prose_are_not_later_changes...` 照样过）

---

### Task 2: core — 沿改名走的链、整条变化、说法

**Files:**
- Modify: `core/src/pystepmap/requirements.py`（`_link_later` 用链求 next / latest；新 dataclass `Step`；`Requirement.history`；`later_text` 改名的说法；`history_text`）
- Test: `core/tests/test_requirements.py`

**Interfaces:**
- Consumes: Task 1 的 `Version.to / evidence / "renamed"`。
- Produces:
  - `@dataclass Step: change: str; kind: str  # first / changed / renamed / deleted; title: str; req: Requirement | None; file: str; differences: list[Difference]; evidence: str`
  - `Requirement.history: list[Step]`（默认 `[]`；只有已归档和 specs/ 的、这条需求在链上时才有；`step.req is r` 的那一步是"这一版"）
  - `later_text(r)`：next 是 renamed 时 `"后来在 {_cite(change)}里改名为「{to}」"`，后面接 latest 的部分同现在。
  - `history_text(r) -> str`：`"a（2026-01-01）→ b（2026-01-02，改名为「新」，这一版）→ c（2026-01-03，改过）→ d（2026-01-04，删掉了）"`；history 少于两步时空串。
  - next 是正文认出来的（`evidence` 非空）时 `later.notes` 加 `f"是按 {_cite(change)}的正文认出来的：「{原句，超过 80 个字截断加…}」"`。

- [ ] **Step 1: 写失败的测试**

```python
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
```

- [ ] **Step 2: 跑，看它们失败**

Run: `uv run pytest -q core/tests/test_requirements.py -k "chain_follows or history_ends"`
Expected: FAIL

- [ ] **Step 3: 实现**

链：`_chain(line_norm, after_order) -> list[Version]`——在这条线的版本里取先后比 after_order 靠后、按（先后，变更名）排第一的；renamed 就换到 `_norm(to)` 那条线、从那个变更的先后接着往后；deleted 停。next 是链的第一步；latest 是最后一步（链只有一步、或者最后一步和同一条线上别的版本先后一样时为 None）。history：从这条需求往前找根（这条线在它之前最早的版本；那个版本所在的变更里有别的线改名成这条线时，接着从那条线在那个变更之前找），再从根往后走 `_chain`；这条需求不在链上时 `history = []`。每一步的 differences：changed / renamed 且前后两版的 req 都读得懂时 `design_differences(前.items, 这.items)`。renamed 的 next 和 changed 一样算 `later.differences`、同样的 notes（"重画过，节点没有变化""那一版读不懂"）。

- [ ] **Step 4: 跑这个文件和命令行的测试**

Run: `uv run pytest -q core/tests/test_requirements.py core/tests/test_cli.py`
Expected: 全过

---

### Task 3: server — 需求接口带上整条变化；MCP 一行；写法说明

**Files:**
- Modify: `server/src/pystepmap_server/requirements_view.py`（version 多 `to`、`evidence`；每条需求多 `history`、`now`）
- Modify: `server/src/pystepmap_server/mcp_tools.py`（`_requirement_text` 加一行；`OPENSPEC_HOW` 加改名的约定）
- Modify: `kit/openspec/flow-rules.yaml`（design 第 16 行那条加改名的约定）、`.claude/skills/flow-style/requirements.md`（第 46 行附近同一句）
- Test: `server/tests/test_api.py`、`server/tests/test_mcp_tools.py`

**Interfaces:**
- Consumes: Task 2 的 `Requirement.history`、`Step`、`history_text`。
- Produces（接口形状，界面用）：
  - `later.next / latest`：`{change, label, kind: changed|renamed|deleted, id, file, to, evidence}`
  - `history`：`[{change, label, kind: first|changed|renamed|deleted, title, id, file, differences: [{kind, text}], evidence, current: bool}]`（少于两步时 `[]`；id 规则同 version：req 为 None 时取那个变更的第一条需求）
  - `now`：history 最后一步不是 deleted、那一版的需求有 comparison 时 `{"title": comparison.line_title or step.title, "line_sid": comparison.line_sid or None}`；否则 `None`。
- 改名约定的原文（三处一样）：`改了功能线的标题时，在提案里写一句「旧标题」改名为「新标题」，新标题照常画整条 flow 块。`

- [ ] **Step 1: 写失败的测试**

`test_api.py` 新测试 `test_requirements_endpoint_gives_the_whole_history_of_a_line_and_where_it_is_now`：在 `example` 项目（转账示例）里写 `archive/2026-01-01-a`（功能线「转账」的旧名字「按余额转账」的 flow 块）、`archive/2026-01-02-b`（功能线「账户转账」的 flow 块 + 正文"「按余额转账」改名为「账户转账」"），GET requirements：

```python
a = by_id["archive/2026-01-01-a"]
assert a["later"]["next"]["kind"] == "renamed" and a["later"]["next"]["to"] == "账户转账"
assert [(s["kind"], s["title"], s["current"]) for s in a["history"]] == [("first", "按余额转账", True), ("renamed", "账户转账", False)]
assert a["history"][1]["evidence"] == "「按余额转账」改名为「账户转账」" and a["history"][1]["id"] == "archive/2026-01-02-b"
assert by_id["archive/2026-01-02-b"]["now"] == {"title": "账户转账", "line_sid": "line:transfer_workflow.py::TransferWorkflow.run"}
assert a["now"] == by_id["archive/2026-01-02-b"]["now"]
```

`test_mcp_tools.py` 新测试 `test_get_requirement_shows_the_line_history_in_one_line`：同样的两个变更，`t.get_requirement(requirement="archive/2026-01-01-a")` 里有 `"这条功能线的变化：a（2026-01-01，这一版）→ b（2026-01-02，改名为「账户转账」）"`。

`test_openspec_instructions_say_how_to_delete_a_line_and_to_redraw_when_the_flow_or_titles_change` 加：`mcp_tools.OPENSPEC_HOW`、rules、skill 三处都含 `"「旧标题」改名为「新标题」"`。

- [ ] **Step 2: 跑，看它们失败**

Run: `uv run pytest -q server/tests/test_api.py -k history server/tests/test_mcp_tools.py -k "history or openspec_instructions"`
Expected: FAIL

- [ ] **Step 3: 实现**

`requirements_view`：先按现在的循环算出每条需求的 item（comparison），再第二遍按 `id` 填 `history`、`now`（now 取 history 最后一步那条需求的 item 的 comparison）。没有 history 的需求 `history: []`、`now` 也照算（最新一版自己就是最后一步时）——只在 history 至少两步时给 now，否则 `None`。`_requirement_text`：history 至少两步时，在头两行之后加 `f"这条功能线的变化：{rq.history_text(r)}"`（`_matching_text` 那条省 token 的路不加）。三处写法说明加约定原文。

- [ ] **Step 4: 跑，看它们通过；连同这两个文件**

Run: `uv run pytest -q server/tests/test_api.py server/tests/test_mcp_tools.py`
Expected: 全过

---

### Task 4: web — "这条功能线的变化"

**Files:**
- Modify: `web/src/api.ts`（`ReqVersion.kind` 加 `'renamed'`、加 `to`、`evidence`；`ReqStep`、`ReqNow` 类型；`Requirement.history`、`now`；`parseReqVersion`、`parseRequirement`）
- Modify: `web/src/requirements.ts`（`listMark` 改名的标记；`historyRows`、`historyNow`）
- Modify: `web/src/components/RequirementPanel.vue`（新 section，放在 `rq-later` 那一行之后、"说明"之前）
- Test: `web/src/requirements.test.ts`、`web/src/api.test.ts`

**Interfaces:**
- Consumes: Task 3 的接口形状。
- Produces:
  - `listMark`：`later.next.kind === 'renamed'` → `{ text: '后来改名', tone: 'muted', tip: later.text }`。
  - `historyRows(r: Requirement, reqs: Requirement[]): HistoryRow[]`，`HistoryRow = { date: string /* 'MM-DD'，没有时 '' */; name: string /* 变更名，去掉日期 */; what: string /* 第一版 / 改过 / 改名为「X」/ 删掉了 */; delta: string /* '+2 −1'，没有差异时 '' */; tip: string; target: Requirement | null; current: boolean }`；tip 是差异原文用 '；' 连起来，有 evidence 时另起一行 `按正文认出来的：「…」`。
  - `historyNow(r: Requirement): { text: string; lineSid: string | null } | null`：`now` 为 null → null；有 line_sid → `{ text: now.title, lineSid }`；没有 → `{ text: '现在的代码里没有这条功能线了', lineSid: null }`。

- [ ] **Step 1: 写失败的测试**

```ts
test('改名、改过、删掉的每一步一行，这一版标出来', () => {
  const rows = historyRows(withHistory, [a, b])
  expect(rows.map((x) => [x.date, x.name, x.what, x.delta, x.current])).toEqual([
    ['01-01', 'a', '第一版', '', true],
    ['01-02', 'b', '改名为「自动退款」', '+1 −1', false],
  ])
  expect(rows[1].tip).toBe('步骤「提交人工审核」后来去掉了；后来加了步骤「通知用户」\n按正文认出来的：「按金额自动退款：改名为“自动退款”」')
  expect(rows[1].target).toBe(b)
  expect(listMark(withHistory)).toEqual({ text: '后来改名', tone: 'muted', tip: withHistory.later!.text })
  expect(historyNow({ ...withHistory, now: { title: '自动退款', line_sid: 'line:x' } })).toEqual({ text: '自动退款', lineSid: 'line:x' })
  expect(historyNow({ ...withHistory, now: { title: '自动退款', line_sid: null } })?.text).toBe('现在的代码里没有这条功能线了')
})
```

`api.test.ts`：`parseRequirements` 读出 `history`、`now`、version 的 `to` / `evidence`；旧后端没有这些字段时 `history: []`、`now: null`、`to: ''`、`evidence: ''`。

- [ ] **Step 2: 跑，看它们失败**

Run（web/）：`npx vitest run src/requirements.test.ts src/api.test.ts`
Expected: FAIL

- [ ] **Step 3: 实现**

类型、解析、两个函数照 Interfaces。面板：`historyRows` 不为空时一段 `<section class="d-sec"><h3>这条功能线的变化</h3>`，每行日期、变更名、what、delta（`title` 是 tip）、`current` 时写"这一版"否则有 target 时"看那一版"按钮（`selectRequirement(reqKeyOf(target))`）；最后一行"现在的代码"：`historyNow` 有 lineSid 时标题加"看实现"按钮（`selectLine(lineSid)`，从 `../state` 引入），没有时灰字。样式照 `rq-later`、`d-list`。

- [ ] **Step 4: 跑前端全部测试、类型检查、打包**

Run（web/）：`npx vitest run && npm run build`
Expected: 全过、打包成功

- [ ] **Step 5: 在真实界面上看一眼**

临时数据目录起一个服务（`PYSTEPMAP_HOME=<临时目录> uv run pystepmap serve --no-open --port 5193`），加一个带 OpenSpec 归档（Task 3 测试里那样的两个变更）的小项目，打开那条已归档需求，截图确认"这条功能线的变化"两行、"现在的代码"一行、"看那一版"能跳过去。

---

### Task 5: server — followup.py 和运行列表接口

**Files:**
- Create: `server/src/pystepmap_server/followup.py`
- Modify: `server/src/pystepmap_server/store.py`（`run_outcomes`）、`server/src/pystepmap_server/api.py`（`list_runs` 带上 `after`、`still_failing`；模块说明里 GET runs 那行补上）
- Test: `server/tests/test_followup.py`（新）、`server/tests/test_api.py`、`server/tests/test_store.py`

**Interfaces:**
- Produces:
  - `Store.run_outcomes(project_id: str, run_ids: list[int]) -> dict[int, list[tuple[str, str]]]`：一次查询取这些运行的 `tests_json`，只留 `(test, outcome)`；`tests_json` 为 NULL 的运行给 `[]`。
  - `@dataclass Followups: after: dict[int, dict]; still_failing: list[dict]  # [{"test", "run"}]，最多 50; count: int`
  - `followups(runs: list[dict], outcomes: dict[int, list[tuple[str, str]]]) -> Followups`：runs 是 `list_runs` 的形状（新的在前）；规则照 spec B 第 3 节；`after` 只给 tests_failed（有失败的测试时）和 error / timeout / cancelled 的运行。
  - `followups_for(store: Store, project_id: str, runs: list[dict]) -> Followups`：按 `(project_id, tuple(运行 id))` 缓存最近 16 份（照 merged.py 的 OrderedDict + 锁）。
  - 接口：`GET /runs` 的每个运行多 `"after"`（没有时 `null`），顶层多 `"still_failing": {"tests": [...], "count": N}`。

- [ ] **Step 1: 写失败的测试**（`test_followup.py`，用纯函数，手写 runs 和 outcomes）

```python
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

def test_a_run_that_did_not_finish_is_settled_by_the_same_command_or_a_full_run():
    runs = [run(4, "ok", command="pytest a.py", scope={"kind": "cli"}), run(3, "error", command="pytest a.py"),
            run(2, "ok", command="pytest -q"), run(1, "timeout", command="pytest -n 4")]
    f = followups(runs, {2: [("a.py::x", "passed")], 4: [("a.py::x", "passed")]})
    assert f.after[3] == {"state": "ran", "by": 4} and f.after[1] == {"state": "ran", "by": 2}

def test_old_runs_without_tests_and_empty_test_ids_say_nothing():
    f = followups([run(2, "ok"), run(1)], {1: [("", ""), ("", "failed")], 2: []})
    assert f.after.get(1) is None and f.count == 0
```

`test_store.py`：`run_outcomes` 取两次运行（一次 `tests=None`）→ `{id1: [("tests/test_a.py::test_x", "passed")], id2: []}`。
`test_api.py`：`test_runs_say_what_became_of_each_failure`——存一次 tests_failed（`t::a` failed）、再存一次 ok（`t::a` passed），GET runs：旧的那次 `after == {"state": "fixed", "by": <新的 id>}`、新的那次 `after is None`、`still_failing == {"tests": [], "count": 0}`。

- [ ] **Step 2: 跑，看它们失败**

Run: `uv run pytest -q server/tests/test_followup.py server/tests/test_store.py -k "outcomes or followup" server/tests/test_api.py -k became`
Expected: FAIL

- [ ] **Step 3: 实现**

照 Interfaces 和 spec B 第 3 节。全量用 `merged.run_kind(run) == "full"`；"跑完了"是 status ∈ {ok, tests_failed}；全量的"没有这个测试"还要 `summary["tests"] > 0`。`open` 按测试 id 排序，最多 20 个；still_failing 按运行 id 从新到旧、同一次按测试 id，最多 50 个。`followup.py` 只导入 store 和 merged。

- [ ] **Step 4: 跑，看它们通过；连同 api、store、导入防护的测试**

Run: `uv run pytest -q server/tests/test_followup.py server/tests/test_store.py server/tests/test_api.py server/tests/test_flows.py -k "followup or outcomes or became or never_load"`
Expected: 全过

---

### Task 6: MCP — project_status 说还没过的测试

**Files:**
- Modify: `server/src/pystepmap_server/mcp_tools.py`（`_run_details` 最后、`_merged_counts` 之前加一行）
- Test: `server/tests/test_mcp_tools.py`

**Interfaces:**
- Consumes: Task 5 的 `followups_for`。
- Produces：有还没过的测试时一行 `f"现在还没过的测试 {count} 个：{名字、名字}（运行 #{r}）"`——名字是测试 id 最后一个 `::` 之后的部分，最多 5 个，多了接"等 {count} 个"；涉及几次运行时写"（运行 #{最新} 等 {n} 次）"。没有时不写。

- [ ] **Step 1: 写失败的测试** `test_project_status_names_the_tests_that_still_fail`：存一次全量 ok、再存一次 cli 部分运行 tests_failed（`tests/test_a.py::test_x` failed），`t.project_status()` 里有 `"现在还没过的测试 1 个：test_x（运行 #"`；再存一次 ok（`test_x` passed）后没有"现在还没过的测试"。

- [ ] **Step 2: 跑，看它失败** — Run: `uv run pytest -q server/tests/test_mcp_tools.py -k still_fail` — Expected: FAIL

- [ ] **Step 3: 实现**（照 Interfaces）

- [ ] **Step 4: 跑这个文件** — Run: `uv run pytest -q server/tests/test_mcp_tools.py` — Expected: 全过

---

### Task 7: web — 运行列表的"后来怎么样了"

**Files:**
- Modify: `web/src/api.ts`（`RunAfter` 类型、`RunInfo.after`、`RunsList.still_failing`、解析）、`web/src/runstate.ts`（`stillFailing` shallowRef，跟 `runs` 一起赋值、清空）、`web/src/runview.ts`（几个纯函数）、`web/src/components/RunPanel.vue`
- Test: `web/src/runview.test.ts`、`web/src/api.test.ts`

**Interfaces:**
- Consumes: Task 5 的接口形状。
- Produces:
  - `type RunAfter = { state: 'fixed' | 'ran'; by: number } | { state: 'open'; open: string[]; open_count: number }`（`'ran'` 之外 `state: 'open'` 没有 open 时 `open: [], open_count: 0`）；`RunInfo.after: RunAfter | null`；`StillFailing = { tests: { test: string; run: number }[]; count: number }`。
  - `followupTag(run: RunInfo): string | null`：fixed → `'后来都过了'`；ran → `'后来跑成了'`；其余 null（照旧的状态名）。
  - `followupText(run: RunInfo): string`：fixed → `` `到 #${by} 都过了` ``；open 且 open_count > 0 → `` `还有 ${n} 个没过` ``；ran → `` `后来 #${by} 跑成了` ``；其余 `''`。
  - `followupDetail(run: RunInfo): string`：fixed → `` `这 ${failed + errors} 个失败的测试到 #${by} 都过了` ``；open → `` `其中 ${n} 个之后还没过` ``；ran → `` `后来 #${by} 跑成了` ``；其余 `''`。
  - `stillFailingHead(sf: StillFailing, runs: RunInfo[]): string`：count > 0 → `` `现在还没过的测试：${count} 个（运行 #${最新}）` ``，涉及几次时 `（运行 #17 等 3 次）`；count 为 0 但有运行的 after 不为 null → `'失败过的测试后来都过了'`；否则 `''`。

- [ ] **Step 1: 写失败的测试**（`runview.test.ts`）

```ts
test('失败后来怎么样了：标签、结果后面的一句、选中时的一句、顶上一行', () => {
  const fixed = { ...failedRun(15, 2), after: { state: 'fixed', by: 16 } } as RunInfo
  const open = { ...failedRun(17, 2), after: { state: 'open', open: ['t::a', 't::b'], open_count: 2 } } as RunInfo
  const ran = { ...errorRun(14), after: { state: 'ran', by: 15 } } as RunInfo
  expect([fixed, open, ran].map(followupTag)).toEqual(['后来都过了', null, '后来跑成了'])
  expect([fixed, open, ran].map(followupText)).toEqual(['到 #16 都过了', '还有 2 个没过', '后来 #15 跑成了'])
  expect(followupDetail(fixed)).toBe('这 2 个失败的测试到 #16 都过了')
  expect(stillFailingHead({ tests: [{ test: 't::a', run: 17 }, { test: 't::b', run: 17 }], count: 2 }, [open])).toBe('现在还没过的测试：2 个（运行 #17）')
  expect(stillFailingHead({ tests: [{ test: 't::a', run: 17 }, { test: 't::c', run: 12 }], count: 2 }, [])).toBe('现在还没过的测试：2 个（运行 #17 等 2 次）')
  expect(stillFailingHead({ tests: [], count: 0 }, [fixed])).toBe('失败过的测试后来都过了')
  expect(stillFailingHead({ tests: [], count: 0 }, [])).toBe('')
})
```

（`failedRun(id, failed)`、`errorRun(id)` 在测试文件里照现有的 RunInfo 样例写。）`api.test.ts`：`parseRuns` 读出 `after`、`still_failing`；旧后端没有时 `after: null`、`still_failing: { tests: [], count: 0 }`。

- [ ] **Step 2: 跑，看它们失败** — Run（web/）：`npx vitest run src/runview.test.ts src/api.test.ts` — Expected: FAIL

- [ ] **Step 3: 实现**

函数照 Interfaces。RunPanel："最近的运行"标题下面一行 `stillFailingHead`（count > 0 时红字 + "展开"，展开列 `testName(t.test).name`、悬停完整 id、后面"#run"，点一行 `selectRun(run)`；为 0 时灰字）；每行状态标签 `followupTag(r) ?? statusName(r.status)`，有 followupTag 时用 `s-muted` 类；结果文字后面有 `followupText` 时接 `` ` · ${followupText(r)}` ``。选中的运行那一节，`rp-result` 下面有 `followupDetail(run)` 时加一行灰字。

- [ ] **Step 4: 跑前端全部测试、打包** — Run（web/）：`npx vitest run && npm run build` — Expected: 全过、打包成功

- [ ] **Step 5: 在真实界面上看一眼**：临时数据目录的服务里，示例项目跑一次全部测试，改坏一个测试用 `pystepmap test` 跑那个文件（有失败），改回来再跑一次（通过）；运行列表里那次失败的标"后来都过了""到 #N 都过了"，顶上一行"失败过的测试后来都过了"；截图确认。

---

### Task 8: 文档和全部检查

**Files:**
- Modify: `docs/platform.md`（需求页签：已归档设计认出正文里的改名、删除，"这条功能线的变化"；运行路径右栏：失败后来怎么样了、现在还没过的测试）、`docs/kit.md`（改名的约定，如果那里讲 flow 块写法）、`docs/claude-code.md`（project_status、get_requirement 多的那一行，如果那里列了它们的输出）

- [ ] **Step 1: 改文档**（先 `grep -n "已归档\|最近的运行\|project_status\|get_requirement" docs/platform.md docs/kit.md docs/claude-code.md` 找到位置，照现有写法各补一两句）

- [ ] **Step 2: 全部检查**

Run: `uv run ruff check . && uv run pystepmap check . && uv run pytest -q -n auto`；web/：`npx vitest run && npm run build`
Expected: ruff 无报错、0 处违规、全部测试通过、打包成功
