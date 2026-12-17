// 需求（GET /requirements，后端 requirements_view.py）给界面用的几样东西：左边列表上的一行、设计图上要标出来的节点
// （和实现对不上的）、右栏的结论 / 差异 / "设计的结局有没有测试走到"、说明文字的分段、地址栏里怎么写一条需求、怎么
// 定位到设计图或实现图上的一个节点。都是纯函数（requirements.test.ts），状态和动作在 state.ts。
// 需求只读：界面上不改需求文件。

import type { ReqComparison, ReqCoverage, ReqDifference, ReqDiffKind, Requirement, ReqVersion } from './api'
import type { ChangeStop } from './diffview'
import type { LineView, ProjectGraph } from './graph'

// ---------------------------------------------------------------------------------------------------------------
// 状态

/** 需求的四种状态（docs/superpowers/specs/2026-11-18-requirements-design.md 第 4 节）；别的写法照原样显示成灰色 */
export const REQ_STATUSES = ['草稿', '已确认', '已实现', '已完成'] as const

const STATUS_CLASS: Record<string, string> = { 草稿: 'st-draft', 已确认: 'st-confirmed', 已实现: 'st-done', 已完成: 'st-finished' }

/** 状态小标签的样式类：草稿灰、已确认蓝、已实现绿框、已完成绿底；不认识的灰 */
export const statusClass = (status: string): string => STATUS_CLASS[status] ?? 'st-other'

/** 按现在的对照结果够得上的状态和写的不一样时的一句；一样时 null */
export function reachableNote(r: Requirement): string | null {
  if (!r.reachable_status || r.reachable_status === r.status) return null
  return `按现在的对照结果，够得上的状态是「${r.reachable_status}」`
}

// ---------------------------------------------------------------------------------------------------------------
// 列表

/**
 * 列表上标题旁的小标记：读不懂（红）、找不到功能线 / 有几处不一致 / 代码里没有了 / 删除块的线还在（琥珀）、已归档的
 * 后来被别的变更改过、删掉了（灰）；对得上时没有
 */
export interface ReqListMark {
  text: string
  tone: 'bad' | 'warn' | 'muted'
  tip: string
}

/** 已归档的最新一版和代码对不上时的说法（和 core 的 requirements.py 逐字一样）：不替人下结论 */
export const ARCHIVED_DRIFT = '最后一次设计之后代码又变了：可能是代码要改，也可能是后来的变更改了标题、没有重画设计'
export const ARCHIVED_GONE = '现在的代码里没有这条功能线了，归档里查不到是哪个变更删的或改了名'

/** 后来那一版（ReqVersion.id）在需求列表里是哪一条；没有编号、找不到时 null */
export function laterTarget(reqs: Requirement[], v: ReqVersion | null): Requirement | null {
  return v?.id ? findReq(reqs, v.id) : null
}

/** 设计图整张变灰、不标节点：已归档、后来被删掉了；或者已归档的最新一版在代码里找不到功能线 */
export function reqDimmed(r: Requirement | null): boolean {
  if (!r) return false
  return r.later?.next.kind === 'deleted' || (r.archived === true && !r.later && !!noLineOf(r.comparison))
}

/** 画布上代替设计图的提示：删除块（没有设计图，先判断它）、读不懂（设计图里没有这条需求）；别的 null */
export function reqCanvasNote(r: Requirement | null, graph: ProjectGraph | null): 'deletes' | 'unreadable' | null {
  if (!r) return null
  if (r.deletes) return 'deletes'
  return designLineSid(graph, r) ? null : 'unreadable'
}

/**
 * 一条需求在列表、选中状态里的 key：需求文件；同一个文件里的第二个 flow 代码块起（OpenSpec 的 design.md 里可以有几块，
 * 编号是 变更名#2、#3……）后面接 #n，不然几块共用一个 key，点哪一块选中的都是第一块。
 */
export function reqKeyOf(r: Requirement): string {
  const n = r.id.includes('#') ? r.id.slice(r.id.lastIndexOf('#')) : ''
  return /^#\d+$/.test(n) ? r.file + n : r.file
}

export interface ReqItem {
  /** 选中、列表 key 用：reqKeyOf（一个项目里不会重复） */
  key: string
  /** OpenSpec 已归档的变更里的：列表里和正在做的分开放 */
  archived: boolean
  id: string
  /** 完整的标题（OpenSpec 的是"变更名：小节标题"）；提示里用 */
  title: string
  status: string
  statusClass: string
  /** 第二行：写的功能线 */
  second: string
  mark: ReqListMark | null
  /** 搜索用 */
  hay: string
  /** OpenSpec 的一个变更（规格）里有几块 flow 时：它们共同的编号（去掉 #n），列表里收成一组；不然空 */
  group: string
  /** 行上（或组的标题上）编号的位置写的：自己的需求是编号；OpenSpec 的是变更名（已归档的去掉 archive/ 和开头的日期） */
  name: string
  /** 行上的标题：OpenSpec 的去掉开头的"变更名："（组里、行上已经写了变更名） */
  short: string
  /** 已归档的变更的归档日期（目录名开头的 YYYY-MM-DD，OpenSpec 归档时加的）；没有时空 */
  date: string
  /** 在组里时的第二行：标题就是功能线时不再写一遍（空） */
  groupSecond: string
}

const ARCHIVE_PREFIX = 'archive/'
const DATED = /^(\d{4}-\d{2}-\d{2})-(.+)$/
const isOpenSpec = (r: Requirement): boolean => r.file.startsWith('openspec/')
/** OpenSpec 的一块 flow 属于哪个变更（规格）：编号去掉 #n */
const changeOf = (r: Requirement): string => r.id.replace(/#\d+$/, '')

const noLineOf = (c: ReqComparison | null): ReqDifference | undefined => c?.differences.find((d) => d.kind === 'no_line')

const LATER_MARK: Record<ReqVersion['kind'], string> = { changed: '后来改过', deleted: '后来删了', renamed: '后来改名' }

export function listMark(r: Requirement): ReqListMark | null {
  if (r.errors.length || (!r.comparison && !r.later)) {
    return { text: '读不懂', tone: 'bad', tip: r.errors.length ? `需求文件读不懂：${r.errors.join('；')}` : '需求文件读不懂，没有和实现对照' }
  }
  // 后来被别的变更改过 / 删掉了：短标记，是哪个变更写在提示里（列表窄，变更名又长，写在标记上会把标题挤没）
  if (r.later) return { text: LATER_MARK[r.later.next.kind], tone: 'muted', tip: r.later.text }
  const c = r.comparison!
  if (r.deletes) return c.matches ? null : { text: '代码里还在', tone: 'warn', tip: c.differences.map((d) => d.text).join('；') }
  const noLine = noLineOf(c)
  if (noLine && r.archived) return { text: '代码里没有了', tone: 'warn', tip: ARCHIVED_GONE }
  if (noLine) return { text: '找不到功能线', tone: 'warn', tip: noLine.text }
  if (c.differences.length) {
    const tip = `设计的流程和实现有 ${c.differences.length} 处不一致`
    return { text: `${c.differences.length} 处不一致`, tone: 'warn', tip: r.engine_switch ? `${tip}\n${r.engine_switch.text}` : tip }
  }
  return null
}

/** "这条功能线的变化"里的一行 */
export interface HistoryRow {
  /** 归档日期 MM-DD；没有时空 */
  date: string
  /** 变更名（去掉 archive/ 和开头的日期） */
  name: string
  /** 第一版 / 改过 / 改名为「X」/ 删掉了 */
  what: string
  /** 和前一步比加了几个、去掉了几个节点：'+2 −1'；没有时空 */
  delta: string
  /** 悬停：差异的原文；从正文认出来的另起一行给原句 */
  tip: string
  /** 点按钮跳到的需求；找不到时 null */
  target: Requirement | null
  /** 按钮上的字：看那一版；删掉的那一步跳到的是那个变更（那里没有这条线的一版），写"打开那个变更" */
  link: string
  /** 就是正在看的这一版 */
  current: boolean
}

const STEP_WHAT: Record<string, string> = { first: '第一版', changed: '改过', deleted: '删掉了' }

/** 整条变化的每一步一行；不到两步时空 */
export function historyRows(r: Requirement, reqs: Requirement[]): HistoryRow[] {
  if (r.history.length < 2) return []
  return r.history.map((s) => {
    const dir = s.change.startsWith(ARCHIVE_PREFIX) ? s.change.slice(ARCHIVE_PREFIX.length) : ''
    const m = DATED.exec(dir)
    const added = s.differences.filter((d) => d.kind === 'later_added').length
    const removed = s.differences.filter((d) => d.kind === 'later_removed').length
    const tip = [s.differences.map((d) => d.text).join('；'), s.evidence ? `按正文认出来的：「${s.evidence}」` : '']
    return {
      date: m ? m[1].slice(5) : '',
      name: m ? m[2] : dir || s.change,
      what: s.kind === 'renamed' ? `改名为「${s.title}」` : STEP_WHAT[s.kind],
      delta: [added ? `+${added}` : '', removed ? `−${removed}` : ''].filter(Boolean).join(' '),
      tip: tip.filter(Boolean).join('\n'),
      target: s.id ? findReq(reqs, s.id) : null,
      link: s.kind === 'deleted' ? '打开那个变更' : '看那一版',
      current: s.current,
    }
  })
}

/** "现在的代码"那一行：现在的标题和能切过去的功能线；代码里找不到时说没有了；没有整条变化、最后删掉了时 null */
export function historyNow(r: Requirement): { text: string; lineSid: string | null } | null {
  if (!r.now) return null
  return r.now.line_sid ? { text: r.now.title, lineSid: r.now.line_sid } : { text: '现在的代码里没有这条功能线了', lineSid: null }
}

/**
 * 列表的行（按后端的顺序，也就是文件名的顺序）；query 按编号、标题、功能线、状态找（不分大小写）。属于哪个变更按全部需求算
 * （搜索只剩一块时还在那个变更的组里）。
 */
export function reqItems(reqs: Requirement[], query = ''): ReqItem[] {
  const q = query.trim().toLowerCase()
  const blocks = new Map<string, number>()
  for (const r of reqs) if (isOpenSpec(r)) blocks.set(changeOf(r), (blocks.get(changeOf(r)) ?? 0) + 1)
  return reqs
    .map((r): ReqItem => {
      const line = r.comparison?.line_title || r.line
      const title = r.title || r.file.split('/').pop() || r.file
      const second = line ? `功能线：${line}` : '没有写功能线'
      let name = r.id
      let short = title
      let date = ''
      let group = ''
      if (isOpenSpec(r)) {
        const change = changeOf(r)
        // 后端的标题是"<变更名>：<小节标题或功能线>"，已归档的变更名是目录名（带日期）
        const dir = r.archived && change.startsWith(ARCHIVE_PREFIX) ? change.slice(ARCHIVE_PREFIX.length) : change
        const m = r.archived ? DATED.exec(dir) : null
        name = m ? m[2] : dir
        date = m ? m[1] : ''
        short = title.startsWith(`${dir}：`) ? title.slice(dir.length + 1) : title === dir ? line || title : title
        group = (blocks.get(change) ?? 0) > 1 ? change : ''
      }
      return {
        key: reqKeyOf(r),
        archived: r.archived === true,
        id: r.id,
        title,
        status: r.status,
        statusClass: statusClass(r.status),
        second,
        mark: listMark(r),
        hay: `${r.id} ${r.title} ${r.line} ${line} ${r.status}`.toLowerCase(),
        group,
        name,
        short,
        date,
        groupSecond: line && line === short ? '' : second,
      }
    })
    .filter((it) => !q || it.hay.includes(q))
}

// 列表的分组：正在做的（自己的需求、OpenSpec 进行中的变更和规格）在上面，一个变更里有几块时收成一个能收起的组；已归档的
// 变更在下面"已归档"一组里，按归档日期再分（日期的组默认收起），同一天里有几块的变更只加一个小标题、不能单独收。
// 能收起的组用 fold 区分（记在浏览器里，groupFold.ts 的 REQ_FOLDS）。

/** 列表里的一项：一条单独的需求，或者同一个变更里的几块 */
export type ReqEntry =
  | { kind: 'item'; item: ReqItem }
  | { kind: 'change'; fold: string; name: string; status: string; statusClass: string; items: ReqItem[] }

export interface ReqDateGroup {
  fold: string
  /** YYYY-MM-DD；目录名不带日期的为空 */
  date: string
  /** 组的标题：日期，或者"没有日期" */
  label: string
  count: number
  entries: ReqEntry[]
}

export interface ReqTree {
  active: ReqEntry[]
  /** 新的日期在前，没有日期的放最后 */
  archived: ReqDateGroup[]
  archivedCount: number
}

/** "已归档"整组的 fold */
export const FOLD_ARCHIVED = 'archived'
const FOLD_CHANGE = 'change:'
const FOLD_DATE = 'date:'

/** 一个组默认收不收：归档日期的组默认收起（已归档的只看得到一串日期），别的默认展开 */
export const foldDefault = (fold: string): boolean => fold.startsWith(FOLD_DATE)

function entriesOf(items: ReqItem[]): ReqEntry[] {
  const out: ReqEntry[] = []
  const changes = new Map<string, Extract<ReqEntry, { kind: 'change' }>>()
  for (const it of items) {
    if (!it.group) {
      out.push({ kind: 'item', item: it })
      continue
    }
    let e = changes.get(it.group)
    if (!e) {
      e = { kind: 'change', fold: FOLD_CHANGE + it.group, name: it.name, status: it.status, statusClass: it.statusClass, items: [] }
      changes.set(it.group, e)
      out.push(e)
    }
    e.items.push(it)
  }
  return out
}

export function reqTree(items: ReqItem[]): ReqTree {
  const dates = new Map<string, ReqItem[]>()
  for (const it of items) if (it.archived) dates.set(it.date, [...(dates.get(it.date) ?? []), it])
  const archived = [...dates]
    .sort(([a], [b]) => (a === '' ? 1 : b === '' ? -1 : b.localeCompare(a)))
    .map(([date, list]): ReqDateGroup => ({ fold: FOLD_DATE + date, date, label: date || '没有日期', count: list.length, entries: entriesOf(list) }))
  return {
    active: entriesOf(items.filter((it) => !it.archived)),
    archived,
    archivedCount: archived.reduce((n, d) => n + d.count, 0),
  }
}

/** 列表上显示的第一条（切到需求、原来看的那条没了时选它）：正在做的第一条，都归档了时最新那天的第一条；没有需求时 null */
export function firstReqKey(reqs: Requirement[]): string | null {
  const tree = reqTree(reqItems(reqs))
  const e = tree.active[0] ?? tree.archived[0]?.entries[0]
  return !e ? null : e.kind === 'item' ? e.item.key : e.items[0].key
}

/** 一条需求（reqKeyOf）在哪几个能收起的组里，从外到里；不在列表里、不在组里时空 */
export function reqFoldsOf(tree: ReqTree, key: string): string[] {
  const has = (e: ReqEntry) => (e.kind === 'item' ? e.item.key === key : e.items.some((it) => it.key === key))
  const change = tree.active.find((e) => e.kind === 'change' && has(e))
  if (change?.kind === 'change') return [change.fold]
  const day = tree.archived.find((d) => d.entries.some(has))
  return day ? [FOLD_ARCHIVED, day.fold] : []
}

// ---------------------------------------------------------------------------------------------------------------
// 地址栏：#/<项目>/req:<编号>（编号在项目里重复或者没有时写需求文件），和功能线的 sid 分得开（那些以 line: 开头）

export const REQ_REF = 'req:'

/** 地址栏里那一段是不是一条需求；是时返回 req: 后面的部分，不是时 null */
export function parseReqRef(s: string): string | null {
  return s.startsWith(REQ_REF) ? s.slice(REQ_REF.length) : null
}

export function reqRef(reqs: Requirement[], r: Requirement): string {
  const unique = r.id !== '' && reqs.filter((x) => x.id === r.id).length === 1
  return REQ_REF + (unique ? r.id : reqKeyOf(r))
}

/** 按地址栏里的写法（带不带 req: 都行）找需求：先按编号（只有一条时），再按需求文件 */
export function findReq(reqs: Requirement[], ref: string): Requirement | null {
  const v = parseReqRef(ref) ?? ref
  if (!v) return null
  const byId = reqs.filter((r) => r.id === v)
  if (byId.length === 1) return byId[0]
  return reqs.find((r) => reqKeyOf(r) === v) ?? reqs.find((r) => r.file === v) ?? byId[0] ?? null
}

// ---------------------------------------------------------------------------------------------------------------
// 设计图

/** 需求在设计图里的功能线 sid；读不懂、图里没有时 null */
export function designLineSid(graph: ProjectGraph | null, r: Requirement | null): string | null {
  if (!graph || !r?.design_line) return null
  return graph.lines.find((l) => l.id === r.design_line)?.sid ?? null
}

/**
 * 在一张图的某个任务函数里按 sid 找节点，给 diffview 的 revealStop 定位用（展开把它收起来的分支、移到画布中间）。
 * 设计图：函数是需求的 design_line；实现图："多了"的节点只在功能线的根函数里（后端只在根函数里报），函数是功能线的 id。
 */
export function nodeStop(graph: ProjectGraph | null, fnKey: string, sid: string): ChangeStop | null {
  const n = graph?.functions[fnKey]?.nodes.find((x) => x.sid === sid)
  return n ? { functionKey: fnKey, nodeId: n.id, kind: 'changed', text: '', where: '', task: fnKey, path: [] } : null
}

/** 实现的功能线（sid）的根函数 key；图里没有这条线时 null */
export function lineRootKey(graph: ProjectGraph | null, lineSid: string): string | null {
  return graph?.lines.find((l) => l.sid === lineSid)?.id ?? null
}

/** 设计的一个结局在设计图里的节点 sid（按标题找；同名的取第一个）；找不到时 null */
export function designOutcomeSid(graph: ProjectGraph | null, r: Requirement | null, title: string): string | null {
  if (!graph || !r?.design_line) return null
  const n = graph.functions[r.design_line]?.nodes.find((x) => x.type === 'end' && (x.title_full || x.title) === title)
  return n?.sid ?? null
}

// ---------------------------------------------------------------------------------------------------------------
// 设计图上的标记

/**
 * 画在设计图节点上的：少了（红）、位置相同只有标题不一样、结局分类不一样、走向不一致（琥珀）；已归档、后来改过的：这个节点后来去掉了、
 * 这个结局后来改了分类（灰）
 */
export type ReqMarkKind = 'missing' | 'retitled' | 'kind' | 'order' | 'later_removed' | 'later_kind'
const MARK_ORDER: ReqMarkKind[] = ['missing', 'retitled', 'kind', 'order', 'later_removed', 'later_kind']
export const REQ_MARK_LABEL: Record<ReqMarkKind, string> = {
  missing: '还没有实现',
  retitled: '标题不一样',
  kind: '分类不一样',
  order: '走向不一致',
  later_removed: '后来去掉了',
  later_kind: '后来改了分类',
}

export interface ReqNodeMark {
  /** 按 少了、标题、分类、走向 排好；第一个决定颜色 */
  kinds: ReqMarkKind[]
  /** 节点上方的一句（几种都有时用"·"连起来） */
  label: string
  /** 落在这个节点上的差异原文 */
  texts: string[]
}

export interface ReqViewMarks {
  /** 画布上的节点 id → 标记 */
  nodes: Map<string, ReqNodeMark>
  /** 折叠着的分支（占位 id）→ 里面有几个标了的节点 */
  counts: Map<string, number>
  /** 标的是后来的变化（这一版被后来的变更改过）：数字用灰色，不说和实现对不上 */
  later: boolean
}

export const emptyReqMarks = (): ReqViewMarks => ({ nodes: new Map(), counts: new Map(), later: false })

const isMarkKind = (k: ReqDiffKind): k is ReqMarkKind => (MARK_ORDER as string[]).includes(k)

/**
 * 设计图的视图上要标出来的节点：每处 少了 / 标题 / 分类 / 走向 的差异按 design_nodes 落到设计图的节点上（走向、分类落在那
 * 条路的结局上）。节点在折叠着的分支里时数到占位上。对得上、读不懂时什么都不标。设计图只有一个函数（根卡片），
 * 节点在画布上的 id 是"<根卡片 id>/<节点 sid>"（viewmodel 的拼法）。
 */
export function reqViewMarks(view: LineView | null, r: Requirement | null): ReqViewMarks {
  const out = emptyReqMarks()
  const root = view?.cards[0]
  if (!view || !root || !r || reqDimmed(r)) return out
  // 后来改过的：只标后来去掉的、改了分类的（后来加的不在这一版的图上）；不然是和实现对不上的
  out.later = !!r.later
  const diffs = r.later ? r.later.differences : r.comparison && !r.comparison.matches ? r.comparison.differences : []
  const bySid = new Map<string, ReqNodeMark>()
  for (const d of diffs) {
    if (!isMarkKind(d.kind)) continue
    for (const sid of d.design_nodes) {
      let m = bySid.get(sid)
      if (!m) bySid.set(sid, (m = { kinds: [], label: '', texts: [] }))
      if (!m.kinds.includes(d.kind)) m.kinds.push(d.kind)
      if (!m.texts.includes(d.text)) m.texts.push(d.text)
    }
  }
  const nodeIds = new Set(view.nodes.map((n) => n.id))
  const foldOf = new Map<string, string>()
  for (const f of view.folds) if (f.collapsed) for (const m of f.members) foldOf.set(m, f.id)
  for (const [sid, m] of bySid) {
    m.kinds.sort((a, b) => MARK_ORDER.indexOf(a) - MARK_ORDER.indexOf(b))
    m.label = m.kinds.map((k) => REQ_MARK_LABEL[k]).join(' · ')
    const id = `${root.id}/${sid}`
    if (nodeIds.has(id)) out.nodes.set(id, m)
    else {
      const fold = foldOf.get(id)
      if (fold) out.counts.set(fold, (out.counts.get(fold) ?? 0) + 1)
    }
  }
  return out
}

// ---------------------------------------------------------------------------------------------------------------
// 右栏

export interface ReqVerdict {
  tone: 'ok' | 'warn' | 'bad' | 'muted'
  text: string
}

/** 结论是不是要人看的问题（琥珀、红）；对得上（绿）、后来改过 / 删掉了（灰）不是 */
export const verdictIsProblem = (v: ReqVerdict): boolean => v.tone === 'warn' || v.tone === 'bad'

/**
 * 画布标题上，需求的功能线不在图上时跟在后面的说明：删除块是删干净了；已归档的最新一版是现在的代码里没有了（不说"还没
 * 有"——它实现过）；别的是还没实现到图上。
 */
export function reqLineAbsentNote(r: Requirement): string {
  if (r.deletes) return '（代码里已经没有了）'
  return r.archived ? '（现在的代码里没有了）' : '（图上还没有）'
}

/**
 * 一句结论：对得上（绿）、有几处不一致 / 功能线找不到（琥珀）、读不懂（红）；已归档、后来被别的变更改过 / 删掉了（灰，
 * 那一句）；已归档的最新一版对不上时说可能是设计过时了；删除块：删干净了（绿）/ 还在（琥珀）
 */
export function reqVerdict(r: Requirement): ReqVerdict {
  const c = r.comparison
  if (r.errors.length || (!c && !r.later)) return { tone: 'bad', text: '需求文件读不懂，没有和实现对照' }
  if (r.later) return { tone: 'muted', text: r.later.text }
  if (!c) return { tone: 'bad', text: '需求文件读不懂，没有和实现对照' }
  if (r.deletes) {
    return c.matches
      ? { tone: 'ok', text: `删掉功能线「${r.line}」：代码里已经没有了` }
      : { tone: 'warn', text: c.differences.map((d) => d.text).join('；') }
  }
  if (c.matches) return { tone: 'ok', text: '设计和实现对得上' }
  const noLine = noLineOf(c)
  if (noLine) return { tone: 'warn', text: r.archived ? ARCHIVED_GONE : noLine.text }
  const n = `和实现有 ${c.differences.length} 处不一致`
  return { tone: 'warn', text: r.archived ? `${n}：${ARCHIVED_DRIFT}` : n }
}

export const REQ_DIFF_NAME: Record<ReqDiffKind, string> = {
  missing: '少了',
  extra: '多了',
  retitled: '标题',
  kind: '分类',
  order: '走向',
  no_line: '功能线',
  not_deleted: '还在',
  later_removed: '去掉了',
  later_added: '加了',
  later_kind: '分类',
  other: '其他',
}

export interface ReqDiffRow {
  kind: ReqDiffKind
  /** 小标签上的字 */
  name: string
  text: string
  /** 设计图上对应的节点 sid（点了在设计图上看）；没有时为空 */
  design: string[]
  /** extra、retitled：实现里那个节点的 sid（点了到功能线上看）；别的为空串 */
  impl: string
}

/** 差异列表（功能线找不到的那一句已经是结论，不再列）；已归档、后来改过的列和后来那一版的差异 */
export function reqDiffRows(r: Requirement): ReqDiffRow[] {
  return (r.later ? r.later.differences : (r.comparison?.differences ?? []))
    .filter((d) => d.kind !== 'no_line')
    .map((d) => ({
      kind: d.kind,
      name: REQ_DIFF_NAME[d.kind],
      text: d.text,
      design: d.design_nodes,
      impl: d.kind === 'extra' || d.kind === 'retitled' ? d.node : '',
    }))
}

const COVERAGE_TEXT: Record<ReqCoverage, { text: string; tone: OutcomeRow['tone'] }> = {
  covered: { text: '✓ 有测试走到', tone: 'ok' },
  uncovered: { text: '没有测试走到', tone: 'bad' },
  uncertain: { text: '不确定（运行之后代码改过）', tone: 'unsure' },
  added: { text: '那次运行里还没有（重新运行测试才知道）', tone: 'unsure' },
  missing: { text: '实现里还没有', tone: 'dim' },
  unknown: { text: '还没有跑完的测试运行', tone: 'dim' },
}

export interface OutcomeRow {
  title: string
  /** 设计的分类 ok / skipped / failed */
  kind: string
  covered: ReqCoverage
  /** 右边的一句；hint 已经说了"还没有跑完的测试运行"时，不知道的那几行为空 */
  text: string
  tone: 'ok' | 'bad' | 'unsure' | 'dim'
}

/**
 * "设计的结局有没有测试走到"：每个结局一行。全都不知道（没有跑完的测试运行）时不在每一行重复，改成上面一句 hint。
 */
export function outcomeRows(r: Requirement): { rows: OutcomeRow[]; hint: string | null } {
  const outcomes = r.comparison?.outcomes ?? []
  const allUnknown = outcomes.length > 0 && outcomes.every((o) => o.covered === 'unknown')
  const rows = outcomes.map((o): OutcomeRow => {
    const t = COVERAGE_TEXT[o.covered]
    return { title: o.title, kind: o.kind, covered: o.covered, text: allUnknown ? '' : t.text, tone: t.tone }
  })
  return { rows, hint: allUnknown ? '还没有跑完的测试运行：在「运行路径」页签里跑一次项目的测试，再点"刷新"' : null }
}

const CJK = /[⺀-鿿　-〿＀-￯]/
const LIST_ITEM = /^([-*+]|\d+[.、)）])\s*/

/**
 * 需求的说明（Markdown 正文原文）分成段落：空行分段；段落里的换行是 Markdown 的软换行——中文接着写（不加空格），
 * 英文之间补一个空格；列表项（- 、1. ）另起一行。每段里的 \n 由 CSS 的 pre-line 显示成换行。
 */
export function descriptionParagraphs(text: string): string[] {
  const out: string[] = []
  for (const block of text.replace(/\r\n?/g, '\n').split(/\n[ \t]*\n/)) {
    const lines = block
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean)
    if (!lines.length) continue
    let para = lines[0]
    for (const l of lines.slice(1)) {
      if (LIST_ITEM.test(l)) para += `\n${l}`
      else para += CJK.test(para.at(-1) ?? '') || CJK.test(l[0]) ? l : ` ${l}`
    }
    out.push(para)
  }
  return out
}
