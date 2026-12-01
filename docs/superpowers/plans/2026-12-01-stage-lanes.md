# 分栏流程图 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 流程图按阶段分栏：一栏一个大步骤，沿主线从左到右，栏默认收起成一张摘要卡片，展开看栏里的小步骤；同时把节点、配色、连线换成样图的观感。

**Architecture:** 分析引擎在函数图上多写一个 `stages` 字段（按空行或阶段注释切函数体最外层的语句）。前端视图模型据此把分栏卡片的节点归栏、处理栏的开合和跨栏连线；排版对每一栏单独调用现有的 ELK 排法，再把栏并排摆开、自己画跨栏连线，最后把分栏卡片当成定好尺寸的盒子和其他任务卡片一起排一次。纵向排法原样保留，工具栏可切换。

**Tech Stack:** Python 3（`ast`，pytest，ruff）；Vue 3 + TypeScript，Vue Flow，elkjs，naive-ui，vitest。

**Spec:** `docs/superpowers/specs/2026-12-01-stage-lanes-design.md`。样图：`.superpowers/brainstorm/87583-1796118751/content/lanes-transfer.html`（浏览器直接打开；间距、颜色、卡片结构以它为准）。

## Global Constraints

- **不要提交**。仓库主人的规矩是直接在 main 上改、提交等主人开口。每个任务最后一步是"跑测试确认"，没有 commit 步骤。
- 跑命令前先补 PATH：`export PATH=/opt/homebrew/bin:$HOME/.local/share/mise/installs/node/22/bin:$PATH`。
- Python：`uv run pytest -q core/tests/<文件>`（只跑相关文件；全量约 2 分钟要放后台）；`uv run ruff check .` 必须全通过。
- 前端：在 `web/` 下 `npx vitest run <文件>`；全部做完后 `npm run build`（`vue-tsc` 类型检查也在这一步）。
- `schema_version` 保持 1；`stages` 是新增的可选字段，旧图没有它时前端照原来排。
- 排版必须能在 vitest 里跑，不依赖浏览器量文字；界面的 DOM 尺寸和排版估算用同一组 `METRICS` 数字。
- 分支的左右只由图定（是在左、否在右），展开、收起、钻入都不变；这条在栏里同样成立。
- 选项 `lanes` 关着时（默认值），所有现有测试的结果一个都不能变。任务 5（观感）改 `METRICS` 时才允许改测试里写死的尺寸。
- 代码注释、界面文字、测试名用中文，照仓库现有的写法；界面文字不编造，照 spec。
- 阶段注释的写法：`# pystepmap: 阶段 <标题>`，冒号全角半角都行，"阶段"也可以写 `stage`，不分大小写。
- 分栏的条件：任务卡片（`kind === 'task'`）展开着、函数的 `stages` 至少 2 个、非隐含节点至少 7 个、选项 `lanes` 开着。
- 验收例子：`examples/transfer` 的 `TransferWorkflow.run` 按空行切出 7 个阶段，栏名依次是：查询请求状态、参数校验、超过单笔限额、查询可用余额、需要人工复核、冻结资金、生成记账分录。

## Review Focus

1. **整个函数体包在一个 try（或 if、for）里**：只有 1 个阶段，不分栏，图和今天一模一样。→ 任务 1、任务 3 各一个测试。
2. **旧图（没有 `stages` 字段）**：`parseProject` 补成空列表，开着 `lanes` 也照原来排，不报错。→ 任务 2。
3. **阶段注释写在嵌套的块里，或紧挨在语句上方**：嵌套里的不认；任何位置的阶段注释都不能变成节点的标题。→ 任务 1。
4. **栏里钻入了一个很宽的函数**：这一栏变宽，后面的栏整体右移，栏和栏、栏里的方框互不重叠。→ 任务 4。
5. **选中的节点所在的栏被收起、或要定位的节点在收起的栏里**：收起时选择清掉不报错；定位时先展开那一栏。→ 任务 6。

---

### Task 1: 引擎切阶段

**Files:**
- Create: `core/src/pystepmap/stages.py`
- Modify: `core/src/pystepmap/model.py`（`Stage` 数据类；`FunctionGraph.stages`；`to_json` 只在非空时写；`from_json` 缺时取空列表）
- Modify: `core/src/pystepmap/build.py`（`_Builder.build` 里算出 `stages`）
- Modify: `core/src/pystepmap/titles.py`（`comment_above` 跳过阶段注释行）
- Modify: `docs/graph-schema.md`（补 `stages` 字段的说明）
- Test: `core/tests/test_stages.py`（新建）、`core/tests/test_diff.py`（加一个用例）

**Interfaces:**
- Produces（`model.py`）：
  ```python
  @dataclass
  class Stage:
      title: str
      line: int       # 这一段的第一行（按注释切时是注释那一行）
      end_line: int   # 这一段的最后一行；相邻两段首尾相接，不留空隙
      source: str     # "auto" | "comment"
  ```
  `FunctionGraph.stages: list[Stage] = field(default_factory=list)`；不到 2 个阶段时是空列表，JSON 里没有这个键。
- Produces（`stages.py`）：
  ```python
  STAGE_MARK: re.Pattern  # ^#\s*pystepmap\s*[:：]\s*(?:阶段|stage)\b\s*[:：]?\s*(.*)$，忽略大小写
  def is_stage_comment(text: str) -> bool            # text 是去掉首尾空白的一行
  def split_stages(fn_node: ast.FunctionDef | ast.AsyncFunctionDef, lines: list[str]) -> list[Stage]
      # 只切，不取名：title 是注释里写的标题或 ""
  def name_stages(spans: list[Stage], nodes: list[Node]) -> list[Stage]
      # 并掉没有节点的段、取名；结果不到 2 个时返回 []
  ```

- [ ] **Step 1: 写失败的测试 `core/tests/test_stages.py`**

  用仓库里现有测试建图的办法（照 `core/tests/test_build_basic.py` 的写法从源码字符串得到 `FunctionGraph`）。用例和断言：

  - `test_blank_lines_cut`：三段语句、段间各一个空行，每段一个调用 → `[s.title for s in fn.stages]` 是三个步骤的标题，`source` 全是 `"auto"`。
  - `test_spans_are_contiguous`：上一段的 `end_line + 1 == 下一段的 line`，最后一段的 `end_line == fn.end_line`。
  - `test_comment_only_line_does_not_cut`：两条语句之间只有一行普通注释、没有空行 → 同一个阶段。
  - `test_stage_comments_override_blank_lines`：函数里有空行，也有两行 `# pystepmap: 阶段 校验` / `# pystepmap：stage 记账` → 只有 `["校验", "记账"]`，`source` 都是 `"comment"`。
  - `test_statements_before_first_stage_comment`：第一行阶段注释之前有一个步骤 → 多出一个排在最前面的阶段，名字是那个步骤的标题，`source == "auto"`。
  - `test_stage_comment_without_title`：`# pystepmap: 阶段` → 名字按自动规则取，`source == "comment"`。
  - `test_title_drops_trailing_question_mark`：一段的第一个节点是判断"超过单笔限额？" → 阶段名 `"超过单笔限额"`（全角半角问号都去）。
  - `test_empty_span_merges_forward`：第一段只有赋值和日志（不成节点）→ 并进第二段；`test_empty_last_span_merges_backward` 同理并进前一段。
  - `test_docstring_is_not_a_stage`：文档注释后面空一行再写语句 → 文档注释不单独成段。
  - `test_single_with_descends`：函数体只有一条 `async with lock:`，里面三段 → 3 个阶段；`with` 的上下文表达式有调用时（`with self.open_session() as s:`）第一栏的名字仍然取 with 里面第一段第一个节点的标题。
  - `test_single_try_is_one_stage`：函数体只有一条 `try` → `fn.stages == []`。
  - `test_fewer_than_two_stages_is_empty`。
  - `test_nested_stage_comment_ignored`：阶段注释写在 `if` 里面 → 不切。
  - `test_stage_comment_is_not_a_node_title`：`# pystepmap: 阶段 校验` 紧挨在一条没有别的标题来源的调用语句上方 → 那个节点的 `title` 不含 `"pystepmap"`；阶段注释上面还有一行普通注释 `# 先查余额` 时，节点标题是 `"先查余额"`。
  - `test_transfer_example_has_seven_stages`：分析 `examples/transfer`，`TransferWorkflow.run` 的阶段名等于 Global Constraints 里那 7 个，顺序一致。
  - `test_json_roundtrip`：`from_json(to_json(g))` 之后 `stages` 相等；没有阶段的函数的 JSON 里没有 `"stages"` 键。

  `core/tests/test_diff.py` 加 `test_stage_changes_are_not_flow_changes`：两版代码只差一个空行（多切一段）和一行阶段注释 → diff 结果为空，两版里每个节点的 `sid` 相同。

- [ ] **Step 2: 跑测试确认失败**

  Run: `uv run pytest -q core/tests/test_stages.py` → 失败（`stages` 模块不存在）。

- [ ] **Step 3: 实现**

  - `split_stages`：取 `fn_node.body`；只有一条 `ast.With` / `ast.AsyncWith` 时换成它的 `body`（只下探这一层）。扫函数体最外层语句之间的行：有阶段注释（缩进等于最外层语句的缩进）时只在注释处切，否则在空行处切。段的范围要首尾相接，第一段从函数体第一条语句的行开始，最后一段到 `fn_node.end_lineno`。
  - `name_stages`：节点按 `line` 落段（`sid` 是 `start`、`end:implicit`、`end:uncaught` 的隐含节点不算）；行号早于第一段的节点（with 自己的步骤节点）不参与取名；空段向后并、最后一段空则向前并（范围跟着并）；名字取段里行号最小的节点的 `title`，去掉末尾的 `？`、`?`。
  - `build.py`：`build()` 在 `self._number_sids()` 之后算 `stages=name_stages(split_stages(fn.node, self.lines), self.nodes)` 传给 `FunctionGraph`（`self.lines` 的实际名字以 `_Builder.__init__` 里的为准）。
  - `titles.comment_above`：收集注释块时跳过 `is_stage_comment` 为真的行（不打断块，也不作为标题）。
  - `model.py`：`to_json` 里对每个函数 `stages` 为空时删掉这个键（和 `_drop_empty(fn, "title_full")` 同一处）；`from_json` 缺键时取 `[]`。

- [ ] **Step 4: 跑测试和检查**

  Run: `uv run pytest -q core/tests/test_stages.py core/tests/test_diff.py core/tests/test_model.py core/tests/test_build_basic.py core/tests/test_build_control.py core/tests/test_stable_ids.py && uv run ruff check .`
  Expected: 全部通过。然后后台跑一次全量 `uv run pytest -q`，确认没有别的测试因为图里多了字段而失败（有快照类的夹具需要更新时，重新生成并核对差异只多了 `stages`）。

- [ ] **Step 5: 更新 `docs/graph-schema.md`**：在函数图的字段表里加 `stages`，写清四个字段、切法一句话、"不到 2 个时没有这个键"、"不进对比"。

---

### Task 2: 视图模型——节点归栏、栏的开合、跨栏连线

**Files:**
- Create: `web/src/graph/lanes.ts`
- Modify: `web/src/graph/types.ts`（`Stage`、`FunctionGraph.stages`，`parseProject` 补空列表）
- Modify: `web/src/graph/collapse.ts`（`CollapseOptions.lanes: boolean`，`DEFAULT_COLLAPSE.lanes = false`）
- Modify: `web/src/graph/viewmodel.ts`（`ViewState.stages`、`emptyState`；`LineView.lanes`；`NodeView.lane`；`buildContent` 接入；`expandAllState` / `expandEverythingState` / `expandAllFunctionState` 把栏也打开）
- Modify: `web/src/graph/index.ts`（导出新类型和函数）
- Modify: `web/src/graph/fixtures/transfer.json`（用任务 1 之后的引擎重新分析 `examples/transfer` 生成，带上 `stages`）
- Test: `web/src/graph/lanes.test.ts`（新建）、`web/src/graph/viewmodel.test.ts`

**Interfaces:**
- Consumes: 图 JSON 里的 `stages: { title, line, end_line, source }[]`（任务 1）。
- Produces:
  ```ts
  // types.ts
  export interface Stage { title: string; line: number; end_line: number; source: 'auto' | 'comment' }
  // FunctionGraph.stages: Stage[]   （parseProject 之后一定有，旧图是 []）

  // viewmodel.ts
  export interface ViewState { cards; folds; drills; stages: Record<string, boolean> }   // true = 展开
  export interface LaneView {
    id: string                 // `${卡片 id}/s${序号}`，序号从 0 起
    card: string
    index: number
    title: string
    source: 'auto' | 'comment'
    expanded: boolean          // 没记过的默认 false
    members: string[]          // 这一栏全部节点的视图 id（不论展开收起、不论是否被折叠挡住），含归到这一栏的隐含节点
    keys: string[]             // 同上，节点的 sid（标记、定位用，和 FoldView.keys 一个用法）
    first: { title: string; subtitle: string }   // 摘要卡片上写的：这一栏第一个非隐含节点
    summary: { nodes: number; ends: { kind: EndKind | null; title: string }[]; endKinds: EndKind[] }
  }
  // LineView.lanes: LaneView[]      （不分栏时是 []）
  // NodeView.lane: string | null    （所在栏的 id；不在分栏卡片里时 null）
  // EdgeView.cross: boolean         （源和终点不在同一栏）

  // lanes.ts（纯函数，不碰界面）
  export const MIN_LANE_NODES = 7
  export function laneEligible(fn: FunctionGraph, lanesOn: boolean): boolean
  export function stageIndexOf(fn: FunctionGraph, n: GraphNode): number
  export const laneId = (cardId: string, index: number): string => `${cardId}/s${index}`
  ```
- 收起的栏：它的节点、栏内连线、栏内的折叠和钻入卡片都不进 `view.nodes` / `view.edges` / `view.folds` / `view.cards`；跨栏连线的那一头改成栏的 id（`src` 或 `dst` 等于 `LaneView.id`）；两头落到同一对端点上的几条线合成一条（`keys` 合并，和折叠占位现有的合并办法一样）；合并后有任何一条是主线，这条就是主线。

- [ ] **Step 1: 写失败的测试**

  `lanes.test.ts`（用 `fixtures/builders.ts` 现有的造图办法，再加一个带 `stages` 的小图）：
  - `stageIndexOf`：行号在第 k 段里 → k；行号早于第一段 → 0；晚于最后一段 → 最后一段；`start`、`end:uncaught` → 0；`end:implicit` → 最后一段（隐含节点按 `implicitKind` 认，不按行号）。
  - `laneEligible`：`stages` 2 个且非隐含节点 7 个 → true；6 个节点 → false；`stages` 为 `[]` → false；`lanesOn` 为 false → false。

  `viewmodel.test.ts`，用更新后的 `transfer.json`：
  - `选项 lanes 关着时和以前一样`：`buildLineView(project, sid, emptyState(), {})` 的结果里 `lanes` 是 `[]`、每个节点 `lane === null`；其余断言沿用现有测试（现有测试不改，全部照过）。
  - `账户转账分 7 栏`：`{ lanes: true }` → `view.lanes.map(l => l.title)` 等于 Global Constraints 里的 7 个名字，`expanded` 全是 false。
  - `收起的栏不出节点`：默认状态下 `view.nodes` 为空（全收起），`view.edges` 是 6 条，依次 `s0→s1 … s5→s6`，`cross` 全为 true、`trunk` 全为 true。
  - `展开一栏`：`setOpen(state, 'stages', laneId(card, 1), true)` → `view.nodes` 恰好是第 2 栏的节点（参数校验、参数不合法？、拒绝并说明原因、参数不合法，已拒绝），它们的 `lane` 是这一栏的 id；连进来的线 `src` 是第 1 栏的 id、`dst` 是"参数校验"；连出去的线 `src` 是"参数不合法？"、`dst` 是第 3 栏的 id，`branch === 'no'`。
  - `分栏时折叠默认展开`：展开第 2 栏后 `view.folds.filter(f => f.collapsed)` 为空（纵向时这条短结局分支默认是折叠的）。
  - `折叠不跨栏`：造一个图——try 体每条路径都返回、后面两个阶段只有经过 except 才能到（照 `collapse.ts` 的 `catchFold` 会把后面的节点都算进折叠）→ 分栏时这个折叠的 `members` 只含和它的入口同一栏的节点；截断后只剩 1 个节点的折叠不在 `view.folds` 里。
  - `隐含节点`：全部展开后，"开始"和"未捕获异常退出"的 `lane` 是第 1 栏，"执行到函数末尾"（造一个没有显式结局的图）在最后一栏。
  - `摘要`：第 2 栏的 `summary.nodes === 4`、`summary.endKinds` 等于 `['failed']`、`first.title === '参数校验'`。
  - `不够格的卡片不分栏`：`fixtures/mini.ts`（节点少）开着 `lanes` → `lanes` 是 `[]`。
  - `旧图`：把 `transfer.json` 里的 `stages` 键删掉再 `parseProject` → `functions[*].stages` 是 `[]`，开着 `lanes` 也不分栏、不抛错。
  - `钻入卡片不分栏`：在展开的栏里钻入一个自己也有 `stages` 的函数 → 钻入卡片的节点 `lane` 等于外层那一栏的 id，`view.lanes` 里没有属于钻入卡片的栏。
  - `全部展开`：`expandAllState(...)` 的结果里 7 栏的 `stages[...]` 都是 true。

- [ ] **Step 2: 跑测试确认失败**

  Run: `npx vitest run src/graph/lanes.test.ts src/graph/viewmodel.test.ts`

- [ ] **Step 3: 实现**

  - `collapse.ts`：`lanes` 只是一个开关，折叠规则本身不动。"分栏时折叠默认展开"和"按栏截断"在 `viewmodel.ts` 的 `buildContent` 里对分栏卡片做（拿到 `FunctionAnalysis.folds` 之后、生成 `FoldView` 之前）：成员过滤成和折叠入口同一栏的；剩 1 个的丢掉；`collapsed` 的默认值改成 false（用户在 `state.folds` 里记过的照用户的）。
  - 分栏只对 `kind === 'task'` 且展开的卡片做；钻入卡片里的节点继承它的锚点节点所在的栏。
  - 收起的栏的端点改写和合并，放在生成 `EdgeView` 的那一段（现有代码对折叠占位已经做同样的事，照它的办法）。
  - 派发连线（`LinkView`）：源节点在收起的栏里时，`src` 改成栏的 id。

- [ ] **Step 4: 跑测试**

  Run: `npx vitest run src/graph` → 全部通过（含没改的现有测试）。

---

### Task 3: 排版——一栏排一次、并排、跨栏连线

**Files:**
- Create: `web/src/graph/lanelayout.ts`
- Modify: `web/src/graph/layout.ts`（`METRICS.lane`；`PositionedBox.kind` 加两种；`layoutLineView` 在 `view.lanes.length > 0` 时走分栏；把 `layoutOnce` 需要的部分导出给 `lanelayout.ts`；`toElkGraph` 支持"这张卡片是定好尺寸的盒子"）
- Modify: `web/src/graph/index.ts`
- Test: `web/src/graph/lanelayout.test.ts`（新建）、`web/src/graph/layout.test.ts`

**Interfaces:**
- Consumes: `LineView.lanes`、`NodeView.lane`、`EdgeView.cross`（任务 2）。
- Produces:
  ```ts
  // layout.ts
  METRICS.lane = { minWidth: 248, pad: 10, head: 38, gap: 46, bodyTop: 28, channel: 14 }
  //   minWidth 收起的栏的宽度；pad 栏的内边距；head 栏头高度；gap 栏之间走线的空隙；
  //   bodyTop 栏头到第一个方框的距离；channel 栏头下面给"跨过一栏的线"留的水平通道的高度（有这种线时才占）
  export interface PositionedBox { id; kind: 'card' | 'node' | 'fold' | 'lane' | 'stage'; parent; x; y; width; height }
  //   'lane'：栏的色带，id = LaneView.id，parent = 卡片 id
  //   'stage'：收起的栏的摘要卡片，id = `${LaneView.id}:card`，parent = LaneView.id
  //   栏里的节点、折叠占位、钻入卡片的 parent 不变（仍是它们的卡片）
  export function stageCardSize(lane: LaneView): Size       // 摘要卡片的尺寸（宽 = minWidth - 2 * pad）
  export function laneHeaderText(lane: LaneView): string    // 两位序号 + 空格 + 阶段名，如 "02 参数校验"
  // lanelayout.ts
  export async function layoutLanes(view: LineView): Promise<Positioned>
  ```
- 连线端点是栏 id 的（栏收起时），折线连到那一栏的摘要卡片上。

- [ ] **Step 1: 写失败的测试 `lanelayout.test.ts`**

  用 `transfer.json` 和 `{ lanes: true }`，先写一个本文件用的检查函数 `noOverlap(boxes)`（同一个 `parent` 下的方框两两不相交）：
  - `全部收起`：7 个 `lane` 方框，`x` 严格递增，相邻两栏的间隔等于 `METRICS.lane.gap`，`y` 相同、`height` 相同、`width` 都是 `METRICS.lane.minWidth`；7 个 `stage` 方框各在自己的栏里；6 条连线每条是一条水平直线（两个点，`y` 相同），从左边摘要卡片的右边到右边摘要卡片的左边。
  - `展开一栏`：第 2 栏的节点都在第 2 栏的方框里面；栏里的节点自上而下（"参数校验"在"参数不合法？"上面）；第 2 栏的宽度不小于 `minWidth`；所有栏仍然等高、顶部对齐。
  - `跨栏连线的走法`：从"参数不合法？"到第 3 栏的线：第一个点在源节点的右边上，最后一个点在终点方框的左边上，中间竖直的那一段的 `x` 落在两栏之间的空隙里（大于第 2 栏的右边、小于第 3 栏的左边），每一段不是水平就是竖直；它的 `label` 方框贴着第一段、不和任何节点方框相交。
  - `同一个空隙里的线不重叠`：造一个图，让同一栏有两条线连到下一栏（if / else 两边都接着往后走）→ 两条线竖直段的 `x` 不同。
  - `跨过一栏的线走栏头下面`：造 spec 5.4 里的例子（try 体没有节点、except 有节点，上一阶段的节点同时连到捕获节点和 try 之后的阶段），三栏都展开 → 跨过中间那栏的线，水平段的 `y` 在栏头的下边和中间那栏第一个方框的上边之间，且这条线不和中间那栏的任何节点方框相交。
  - `钻入把栏撑宽`（Review Focus 4）：在第 2 栏里钻入"参数校验"调用的函数 → 第 2 栏变宽，第 3 栏的 `x` 大于第 2 栏的右边加 `gap` 减 1；全图 `noOverlap` 成立。
  - `子任务卡片和派发连线`：用现有带派发的夹具（`fixtures/chain.ts` 或 `runs.ts` 里有子任务的那个，必要时给它加 `stages`）→ 子任务卡片在分栏卡片的下方、不相交；派发连线的第一个点在派发节点上（栏收起时在摘要卡片上），随后沿所在栏的右内边往下，不进入别的栏的方框。
  - `尺寸`：`positioned.width`、`positioned.height` 包住所有方框和连线的点。
  - `不分栏时走老路`：`layout.test.ts` 现有测试全部照过；再加一条：开着 `lanes` 但卡片不够格时，`layoutLineView` 的结果和关着时逐字段相等。
  - `整个函数体在一个 try 里`（Review Focus 1）：开着 `lanes`，结果和关着时相等。

- [ ] **Step 2: 跑测试确认失败**

  Run: `npx vitest run src/graph/lanelayout.test.ts`

- [ ] **Step 3: 实现 `layoutLanes`**

  三遍：
  1. **每一栏**：展开的栏，把它的节点、栏内连线、折叠占位、嵌在里面的钻入卡片切成一个只有一张"卡片"的小 `LineView`，交给现有的 `layoutOnce`（连同"标签放不下就加宽再排"的那个循环），得到这一栏内容的相对坐标和内容的宽高。收起的栏，内容就是一张 `stageCardSize` 的摘要卡片。
  2. **并排**：栏宽 = max(`minWidth`, 内容宽 + 2 × `pad`)；栏从左到右摆，间隔 `gap`；栏高取最高的一栏；有跨过一栏的线时所有栏的 `bodyTop` 多留 `channel`。把每栏的内容平移到位。然后画跨栏连线：相邻栏的——出源节点右边，水平到空隙，竖直到终点的高度，水平进终点左边；同一个空隙里按源节点从上到下的顺序分配竖直段的 `x`，间隔 8。跨过一栏的——出源节点右边到空隙，竖直上到通道，水平走到终点前的空隙，竖直下到终点的高度，进终点左边。标签用现有的 `labelSize`，贴在第一段上方。
  3. **顶层**：分栏卡片的尺寸 = 栏的总宽高加卡片的标题栏和内边距（`cardHeaderHeight()`、`METRICS.card.inner`）。把整条线再交给 `toElkGraph` 排一次，这次分栏卡片是定好尺寸、没有子节点的盒子（给 `toElkGraph` 加一个 `fixed: Map<string, Size>` 参数），从分栏卡片里出发的派发连线暂时从卡片出发。排完把第 2 步的坐标平移到卡片的位置，再把派发连线的起点接回去：节点右边 → 所在栏的右内边 → 往下到卡片下边 → 接上 ELK 给的那条线。

  `layoutLineView` 开头：`if (view.lanes.length) return layoutLanes(view)`。

- [ ] **Step 4: 跑测试**

  Run: `npx vitest run src/graph` → 全部通过。有真实项目的图时再按仓库的办法验一遍：`PYSTEPMAP_TEST_GRAPHS=<目录> npx vitest run src/graph/layout.test.ts`。

---

### Task 4: 画布——栏、摘要卡片、切换、开合

**Files:**
- Create: `web/src/components/nodes/LaneNode.vue`（栏的色带和栏头）
- Create: `web/src/components/nodes/StageCardNode.vue`（收起的栏的摘要卡片）
- Create: `web/src/laneMode.ts`、`web/src/laneMode.test.ts`
- Modify: `web/src/components/nodes/types.ts`（`LaneData`、`StageData`）
- Modify: `web/src/components/FlowCanvas.vue`（两种新节点；工具栏的切换；小地图的颜色）
- Modify: `web/src/state.ts`（把 `lanes` 选项传给 `buildLineView`；`toggleLane`；`expandAll` / `resetDefault` 带上栏）
- Modify: `web/src/styles/canvas.css`（栏、栏头、摘要卡片的样式）

**Interfaces:**
- Consumes: `LaneView`、`PositionedBox` 的 `'lane'` / `'stage'`、`laneHeaderText`、`stageCardSize`（任务 2、3）。
- Produces:
  ```ts
  // laneMode.ts —— 写法照 panelWidth.ts（localStorage 读写都包 try/catch）
  export const LANE_MODE_KEY = 'pystepmap.laneMode'
  export function loadLaneMode(): boolean          // 没存过、读不了时 true
  export function saveLaneMode(on: boolean): void
  // state.ts
  export const laneMode: Ref<boolean>
  export function setLaneMode(on: boolean): void   // 存、重建视图、重排
  export function toggleLane(lane: LaneView): void // 展开 / 收起；收起时如果选中的节点在这一栏里，清掉选择
  ```

- [ ] **Step 1: 写失败的测试 `laneMode.test.ts`**：没存过 → true；存 false 再读 → false；`localStorage` 抛错时读回 true、存不抛错（照 `panelWidth.test.ts` 的办法模拟）。

- [ ] **Step 2: 跑测试确认失败**：`npx vitest run src/laneMode.test.ts`

- [ ] **Step 3: 实现 `laneMode.ts`，跑测试通过。**

- [ ] **Step 4: 接进 `state.ts`**：所有调用 `buildLineView` / `buildFunctionView` / `expandAllState` 等并传折叠选项的地方带上 `lanes: laneMode.value`；需求的设计图（`reqMode`）一律传 false。`toggleLane` 照 `toggleCard` 的写法（`setOpen(viewState, 'stages', lane.id, !lane.expanded)`，然后走现有的"重建视图、重排、保持视口"的流程）。

- [ ] **Step 5: 两个组件和画布**

  - `LaneNode.vue`：一个 `data.width × data.height` 的圆角色带，顶上是栏头（`laneHeaderText`，右边"展开 ▸ / 收起 ▾"），点栏头调 `toggleLane`。色带本身不挡鼠标（`pointer-events: none`，栏头除外），不然拖不动画布、点不到里面的节点。
  - `StageCardNode.vue`：标题 `lane.first.title`、等宽小字 `lane.first.subtitle`、一行胶囊：`N 个节点` 加每种结局一个（"成功收尾""失败收尾""跳过收尾""异常收尾"，颜色用结局色）、右下角"▸ 展开"。点卡片或"展开"调 `toggleLane`；键盘回车同样。结构和类名照样图里收起的卡片。
  - `FlowCanvas.vue`：把 `'lane'`、`'stage'` 两种方框变成 Vue Flow 节点（层级：卡片 < 栏 < 连线 < 节点，照现有的 zIndex 约定排）；工具栏在"全部展开"左边加一个两段的切换"分栏 / 纵向"，绑 `laneMode` / `setLaneMode`，悬停提示"分栏：一栏一个大步骤；纵向：所有节点自上而下排"；需求模式下不显示这个切换。小地图里栏用比卡片略亮的颜色、摘要卡片用节点的颜色。
  - `canvas.css`：照样图的 `.lane`、`.lane-head`、收起的 `.card` 那几段样式，颜色先用现有变量，任务 5 统一换。

- [ ] **Step 6: 构建并看实物**

  Run: `npx vitest run && npm run build`
  然后起服务看 `examples/transfer`：`uv run pystepmap serve --no-open`，用记忆里的无界面浏览器截图办法截账户转账这条线，对着样图看：7 栏收起；点栏头能开合；切到"纵向"和今天一样；刷新后切换的选择还在。

---

### Task 5: 观感——节点卡片、配色、连线、尺寸

**Files:**
- Modify: `web/src/graph/layout.ts`（`METRICS.node` / `pill` / `fold` / `label`、`nodeSize`、`foldSize`、`SPACING`）
- Modify: `web/src/components/nodes/BlockNode.vue`、`EndNode.vue`、`StartNode.vue`、`FoldNode.vue`、`GotoNode.vue`、`TaskCardNode.vue`
- Modify: `web/src/components/edges/PolyEdge.vue`
- Modify: `web/src/styles/canvas.css`、`web/src/styles/app.css`（只动画布用到的变量）、`web/src/theme.ts`
- Test: `web/src/graph/layout.test.ts`（更新写死的尺寸）、`web/src/graph/lanelayout.test.ts`

**Interfaces:**
- Consumes: 任务 3、4 的方框和组件。
- Produces: `METRICS.node` 的新数值——`titleFont: 14.5`、`titleLine: 20`、`subFont: 11`、`subLine: 15`、`padX: 13`、`padY: 11`、`minWidth: 200`、`maxWidth: 280`，新增 `pillRow: 26`（类型胶囊那一行的高度，含上边距）、`dot: 22`（右上角圆点让出的宽度）；去掉左边图标占的 `icon` 宽度（能钻入的节点的钻入按钮放到胶囊那一行的右边）。`nodeSize` 的高度 = 上下内边距 + 标题行数 × `titleLine` +（有副标题时）`subLine + 3` + `pillRow`。

这一任务允许修改现有测试里写死的像素数；逻辑性的断言（谁在谁上面、是否相交、分支左右）不许改。

- [ ] **Step 1: 改 `METRICS` 和 `nodeSize`，跑 `npx vitest run src/graph`**，把因为尺寸变了而失败的断言更新到新数值，逐条确认失败原因只是尺寸。

- [ ] **Step 2: 节点组件和样式，照样图**

  - 画布变量：画布底 `#171b25`、栏 `#1b202c`、栏描边 `#2a3142`、栏头 `#141821`、卡片 `#222838`、卡片描边 `#353d52`、选中 `#22b8d6`；现有的类型色、结局色不动。新变量加在 `app.css` 的 `:root` 里，画布相关的样式引用它们；侧边栏、详情栏、顶栏用的 `--panel`、`--ink` 等不动。
  - 步骤、判断、循环、捕获（`BlockNode.vue`）：圆角 14、2px 描边、右上角类型色圆点带同色淡晕、标题、等宽副标题、底下一行类型胶囊（"步骤""判断""循环""捕获异常"）；判断节点不再整圈琥珀色描边。
  - 结局（`EndNode.vue`）：虚线描边的卡片，圆点和胶囊用结局色，胶囊文字用 `END_NAME`；"开始"（`StartNode.vue`）保持小胶囊。
  - 选中：描边 `#22b8d6`、外晕 `0 0 0 3px rgba(34,184,214,.18)`、底色 `#1d3340`；悬停：描边 `#4a5470`、上移 1px。
  - 现有标记的新位置（一个都不能丢）："新增 / 改动"角标仍在右上角外沿，有角标时圆点挪到标题左边；变化数、没走到的结局数在右下角；运行耗时在右上角外沿（和角标同时出现时并排）；小标记"派发""推测""目标不明"放在胶囊那一行、类型胶囊右边；收起按钮在卡片底边中间外沿；运行路径的蓝色竖条仍在左边。
  - 折叠占位（`FoldNode.vue`）、跳转（`GotoNode.vue`）、任务卡片标题栏（`TaskCardNode.vue`）：只换圆角、描边、底色，结构不动。
  - 连线（`PolyEdge.vue`）：1.6px、`#56617d`、圆角折线、小箭头；主线 2px、略亮；分支标签是带描边的小方块。选中一个节点时，和它相连的线变亮，其余线透明度降到 0.35；没有选中时全部正常。运行路径、对比的连线着色规则照旧，优先级高于这条。

- [ ] **Step 3: 构建并截图对照**

  Run: `npx vitest run && npm run build`
  截账户转账的三张：分栏全收起、分栏全展开、纵向。对着样图检查卡片、颜色、线；再切到"运行路径"页签和开着对比基准各截一张，确认标记都在、没有互相压住。发现压住就调位置，调完重新截。

---

### Task 6: 收起的栏上的标记，和自动展开

**Files:**
- Modify: `web/src/diffview.ts`、`web/src/runview.ts`、`web/src/requirements.ts`（或 `reqMarks` 实际所在的文件）
- Modify: `web/src/state.ts`（`revealElement`、`revealWalked`、`focusElement`、`focusDesignNode`、从地址栏打开节点的那条路）
- Modify: `web/src/components/nodes/StageCardNode.vue`
- Test: `web/src/diffview.test.ts`、`web/src/runview.test.ts`、`web/src/state.test.ts`

**Interfaces:**
- Consumes: `LaneView.keys` / `members`、`ViewState.stages`（任务 2）；`StageCardNode.vue`（任务 4）。
- Produces: 现有的标记表多了以栏 id 为键的条目，不加新的表：
  - `marks.counts.get(lane.id)`：收起的栏里几处变化；`marks.nodes.get(lane.id)`：里面有新增 / 改动的节点时 `'added'` / `'changed'`（有改动就算 `'changed'`，全是新增才算 `'added'`）。
  - `canvasRunMarks.nodes.get(lane.id)`：走过 / 没走过；`stops`、`uncoveredInside.get(lane.id)`：失败停在里面、里面没走到的结局数。
  - `runNodeClasses(m, id, kind)` 的 `kind` 加 `'lane'`，规则和 `'fold'` 一样。

- [ ] **Step 1: 写失败的测试**

  - `diffview.test.ts`：账户转账、开着 `lanes`、全收起，对比基准里改了"参数校验"这个节点 → `marks.counts.get(第 2 栏 id) === 1`、`marks.nodes.get(第 2 栏 id) === 'changed'`，别的栏没有条目；展开第 2 栏后栏上没有计数，标记回到节点自己身上。
  - `runview.test.ts`：用现有的运行夹具，选一个在"参数不合法"处结束的测试 → 第 1、2 栏是"走过"，第 3 到 7 栏是"没走过"（变暗的类名）；选失败的测试 → 停点所在的那一栏有红圈的类名；开着"在图上标出没走到的结局"时，有没走到的结局的栏 `uncoveredInside` 有数。
  - `state.test.ts`（Review Focus 5）：
    - `定位到收起的栏里的节点会先展开那一栏`：全收起时 `revealElement` 一个第 4 栏里的节点 → 之后 `viewState.stages[第 4 栏 id] === true`，`view.nodes` 里有这个节点，别的栏仍然收起。
    - `revealWalked` 展开选中的测试走过的栏。
    - `收起选中节点所在的栏会清掉选择`：选中第 2 栏里的节点后 `toggleLane(第 2 栏)` → `selection.value === null`，不抛错。
    - `resetDefault` 之后所有栏回到收起。

- [ ] **Step 2: 跑测试确认失败**：`npx vitest run src/diffview.test.ts src/runview.test.ts src/state.test.ts`

- [ ] **Step 3: 实现**

  三个标记模块里，凡是处理"节点被折着的东西挡住时把标记记到挡住它的东西上"的地方（现在是折叠占位和收起的卡片：`diffview.ts` 的 `foldOf` 那一段、`runview.ts` 遍历 `view.folds` 的几处），都加上"节点在收起的栏里时记到栏 id 上"。优先级：节点先看是不是在收起的栏里，再看折叠——收起的栏里的折叠不在视图里。
  自动展开：`state.ts` 里所有"为了定位把折叠打开"的地方（`setOpen(s, 'folds', f.id, true)` 的那几处）同时把目标所在的栏打开；找栏用 `view.lanes.find(l => !l.expanded && l.keys.includes(sid))`。
  `StageCardNode.vue`：按上面的表画角标、外圈、竖条、红圈、变暗，类名和提示文字沿用折叠占位（`FoldNode.vue`）现有的。

- [ ] **Step 4: 跑测试、构建、截图**

  Run: `npx vitest run && npm run build`
  截两张确认：对比基准下全收起的账户转账（有变化的栏有角标）；运行路径下选中一个测试（走过的栏有竖条，没走过的变暗）。

---

### Task 7: 文档和截图

**Files:**
- Modify: `docs/platform.md`（讲分栏：栏是什么、怎么开合、"分栏 / 纵向"切换、哪些情况不分栏）
- Modify: `docs/kit.md` 或 `docs/claude-code.md`（看哪一篇讲 `# pystepmap: 入口`，阶段注释写在它旁边：写法、只认函数体最外层、写了注释的函数只按注释切）
- Modify: `.claude/skills/flow-style/SKILL.md`（实际路径以仓库里的为准；加一小段：编排函数用空行分段，段就是图上的栏；要自己起栏名时写阶段注释）
- Modify: `README.md`、`docs/images/overview.png`、`diff.png`、`requirement.png`、`run-paths.png`

- [ ] **Step 1: 写文档**。每处只写用的人需要知道的，不写实现。

- [ ] **Step 2: 重拍 4 张截图**。窗口尺寸、所选的线和原图一致（`overview.png` 改成分栏、展开其中两栏的样子），用记忆里的无界面浏览器办法拍。需求那张的画布仍是纵向排法，但节点观感变了，也要重拍。

- [ ] **Step 3: 最后的全量检查**

  Run（全量 pytest 放后台）：`uv run pytest -q`、`uv run ruff check .`、`cd web && npx vitest run && npm run build`
  Expected: 全部通过。把结果和 7 个任务各自改了什么告诉主人，等主人说提交。
