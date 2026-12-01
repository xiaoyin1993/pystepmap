import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { mini, miniLine } from './fixtures/mini'
import { helper, ifelse, ifelseCase, parentCase, skipCase, spanCase, spanTightCase } from './fixtures/lanes'
import { laneEligible, laneId, stageIndexOf } from './lanes'
import { parseProject, type ProjectGraph } from './types'
import { buildLineView, emptyState, expandAllState, expandEverythingState, setOpen, type LineView, type ViewState } from './viewmodel'

const raw = JSON.parse(readFileSync(new URL('./fixtures/transfer.json', import.meta.url), 'utf8'))
const transfer: ProjectGraph = parseProject(raw)
const T = transfer.lines[0].sid
const ON = { lanes: true }
const NAMES = ['查询请求状态', '参数校验', '超过单笔限额', '查询可用余额', '需要人工复核', '冻结资金', '生成记账分录']
const open = (v: LineView, ...idx: number[]): ViewState =>
  idx.reduce((s, i) => setOpen(s, 'stages', v.lanes[i].id, true), emptyState())
const titles = (v: LineView) => v.nodes.map((n) => n.title)

describe('节点归栏', () => {
  const node = (id: string) => ifelse.nodes.find((n) => n.id === id)!
  it('行号落在哪一段就归哪一栏；早于第一段的归第一栏，晚于最后一段的归最后一栏', () => {
    expect(['n2', 'n5', 'n7', 'n9', 'n11'].map((id) => stageIndexOf(ifelse, node(id)))).toEqual([0, 0, 1, 1, 2])
    expect(stageIndexOf(ifelse, { ...node('n2'), line: 1 })).toBe(0)
    expect(stageIndexOf(ifelse, { ...node('n2'), line: 999 })).toBe(2)
  })
  it('开始、未捕获异常退出在第一栏，执行到函数末尾在最后一栏（按 sid 认，不看行号）', () => {
    expect(['n1', 'n13', 'n12'].map((id) => stageIndexOf(ifelse, node(id)))).toEqual([0, 0, 2])
  })
  it('分栏的条件：开着、有两个以上的阶段；不看节点多少', () => {
    expect(laneEligible(ifelse, true)).toBe(true)
    expect(laneEligible(ifelse, false)).toBe(false)
    expect(laneEligible({ ...ifelse, stages: undefined }, true)).toBe(false)
    expect(laneEligible({ ...ifelse, stages: ifelse.stages!.slice(0, 1) }, true)).toBe(false)
    const tiny = { ...ifelse, nodes: ifelse.nodes.filter((n) => ['n1', 'n2', 'n7', 'n13'].includes(n.id)) }
    expect(laneEligible(tiny, true)).toBe(true)
  })
})

describe('分栏的视图', () => {
  it('选项关着时和以前一样：没有栏，节点不归栏', () => {
    const v = buildLineView(transfer, T)
    expect(v.lanes).toEqual([])
    expect(v.nodes.every((n) => n.lane === null)).toBe(true)
    expect(v.edges.some((e) => e.cross)).toBe(false)
  })

  it('账户转账分 7 栏，默认都收起：没有节点，6 条线一栏连一栏，都在主线上', () => {
    const v = buildLineView(transfer, T, emptyState(), ON)
    expect(v.lanes.map((l) => l.title)).toEqual(NAMES)
    expect(v.lanes.map((l) => l.expanded)).toEqual(Array(7).fill(false))
    expect(v.lanes.map((l) => l.id)).toEqual(NAMES.map((_, i) => laneId(v.cards[0].id, i)))
    expect(v.nodes).toEqual([])
    expect(v.folds).toEqual([])
    expect(v.edges.map((e) => [e.src, e.dst])).toEqual(v.lanes.slice(0, 6).map((l, i) => [l.id, v.lanes[i + 1].id]))
    expect(v.edges.every((e) => e.cross && e.trunk && e.label === '')).toBe(true)
  })

  it('展开一栏：只有这一栏的节点；进来的线从上一栏的摘要来，出去的线从判断的"否"到下一栏', () => {
    const base = buildLineView(transfer, T, emptyState(), ON)
    const v = buildLineView(transfer, T, open(base, 1), ON)
    expect(titles(v)).toEqual(['参数校验', '参数不合法？', '拒绝并说明原因', '参数不合法，已拒绝'])
    expect(v.nodes.every((n) => n.lane === v.lanes[1].id)).toBe(true)
    expect(v.lanes.map((l) => l.expanded)).toEqual([false, true, false, false, false, false, false])
    const id = (t: string) => v.nodes.find((n) => n.title === t)!.id
    const cross = v.edges.filter((e) => e.cross).map((e) => [e.src, e.dst, e.branch])
    expect(cross).toContainEqual([v.lanes[0].id, id('参数校验'), null])
    expect(cross).toContainEqual([id('参数不合法？'), v.lanes[2].id, 'no'])
    expect(v.edges.filter((e) => !e.cross).map((e) => [e.src, e.dst])).toEqual([
      [id('参数校验'), id('参数不合法？')],
      [id('参数不合法？'), id('拒绝并说明原因')],
      [id('拒绝并说明原因'), id('参数不合法，已拒绝')],
    ])
  })

  it('分栏时折叠默认展开（纵向时这条短结局分支默认是折叠的），仍然可以手动收起', () => {
    const plain = buildLineView(transfer, T)
    expect(plain.folds.some((f) => f.collapsed)).toBe(true)
    const base = buildLineView(transfer, T, emptyState(), ON)
    const s = open(base, 1)
    const v = buildLineView(transfer, T, s, ON)
    expect(v.folds.length).toBeGreaterThan(0)
    expect(v.folds.filter((f) => f.collapsed)).toEqual([])
    expect(v.folds.every((f) => f.lane === v.lanes[1].id)).toBe(true)
    const shut = buildLineView(transfer, T, setOpen(s, 'folds', v.folds[0].id, false), ON)
    expect(shut.folds[0].collapsed).toBe(true)
    expect(titles(shut)).toEqual(['参数校验', '参数不合法？'])
  })

  it('摘要：这一栏的节点数、结局、第一个节点', () => {
    const v = buildLineView(transfer, T, emptyState(), ON)
    const l = v.lanes[1]
    expect(l.summary.nodes).toBe(4)
    expect(l.summary.endKinds).toEqual(['failed'])
    expect(l.summary.ends).toEqual([{ kind: 'failed', title: '参数不合法，已拒绝' }])
    expect(l.first).toEqual({ title: '参数校验', subtitle: 'self.validate' })
    expect(l.keys).toHaveLength(4)
    expect(v.lanes[6].summary.endKinds).toEqual(['ok'])
    // 第一栏还放着开始、未捕获异常退出：成员里有，节点数、结局里不算
    expect(v.lanes[0].members).toHaveLength(v.lanes[0].summary.nodes + 2)
    expect(v.lanes[0].summary.endKinds).toEqual(['skipped'])
  })

  it('隐含节点：开始、未捕获异常退出在第一栏，执行到函数末尾在最后一栏', () => {
    const { project, sid } = ifelseCase
    const v = buildLineView(project, sid, expandAllState(project, sid, emptyState(), ON), ON)
    const lane = (implicit: string) => v.nodes.find((n) => n.implicit === implicit)!.lane
    expect([lane('start'), lane('uncaught'), lane('end')]).toEqual([v.lanes[0].id, v.lanes[0].id, v.lanes[2].id])
  })

  it('同一栏的两个分支都接着往后走：两条跨栏的线；这一栏收起时并成一条', () => {
    const { project, sid } = ifelseCase
    const closed = buildLineView(project, sid, emptyState(), ON)
    expect(closed.edges.map((e) => [e.src, e.dst])).toEqual([
      [closed.lanes[0].id, closed.lanes[1].id],
      [closed.lanes[1].id, closed.lanes[2].id],
    ])
    expect(closed.edges[0].keys).toEqual(['n4|n7|next|', 'n5|n7|next|'])
    const v = buildLineView(project, sid, open(closed, 0), ON)
    expect(v.edges.filter((e) => e.cross && e.dst === v.lanes[1].id).map((e) => v.nodes.find((n) => n.id === e.src)!.title)).toEqual([
      '人工复核',
      '自动通过',
    ])
  })

  it('跨过一栏的线：try 里没有节点时，上一栏既连到捕获节点，也连到 try 之后的阶段', () => {
    const { project, sid } = skipCase
    const v = buildLineView(project, sid, emptyState(), ON)
    expect(v.edges.map((e) => [e.src, e.dst])).toEqual([
      [v.lanes[0].id, v.lanes[1].id],
      [v.lanes[0].id, v.lanes[2].id],
    ])
  })

  it('折叠不跨栏：捕获的折叠只留和捕获节点同一栏的节点；只剩它自己时没有这个折叠', () => {
    const plain = buildLineView(spanCase.project, spanCase.sid, { ...emptyState(), folds: {} })
    const wide = plain.folds.find((f) => f.kind === 'catch')!
    expect(wide.keys).toEqual(['n5', 'n6', 'n8', 'n9', 'n11', 'n12'])
    const all = expandAllState(spanCase.project, spanCase.sid, emptyState(), ON)
    const v = buildLineView(spanCase.project, spanCase.sid, all, ON)
    expect(v.folds.find((f) => f.kind === 'catch')!.keys).toEqual(['n5', 'n6'])
    expect(titles(v)).toContain('准备重试')
    const tight = buildLineView(spanTightCase.project, spanTightCase.sid, expandAllState(spanTightCase.project, spanTightCase.sid, emptyState(), ON), ON)
    expect(tight.folds.filter((f) => f.kind === 'catch')).toEqual([])
    expect(tight.nodes.filter((n) => n.implicit === null)).toHaveLength(9)
  })

  it('不够格的卡片不分栏；旧图（没有 stages）开着也不分栏', () => {
    expect(buildLineView(mini, miniLine.sid, emptyState(), ON).lanes).toEqual([])
    const old = JSON.parse(JSON.stringify(raw))
    for (const f of Object.values<{ stages?: unknown }>(old.functions)) delete f.stages
    const p = parseProject(old)
    expect(Object.values(p.functions).every((f) => f.stages === undefined)).toBe(true)
    const v = buildLineView(p, p.lines[0].sid, emptyState(), ON)
    expect(v.lanes).toEqual([])
    expect(v.nodes).toEqual(buildLineView(p, p.lines[0].sid).nodes)
  })

  it('钻入卡片不分栏：里面的节点跟着被钻入的步骤所在的栏', () => {
    const { project, sid } = ifelseCase
    expect(laneEligible(helper, true)).toBe(true)
    const base = buildLineView(project, sid, emptyState(), ON)
    const s0 = open(base, 0)
    const step = buildLineView(project, sid, s0, ON).nodes.find((n) => n.title === '准备数据')!
    const v = buildLineView(project, sid, setOpen(s0, 'drills', step.drills[0].id, true), ON)
    expect(v.lanes).toHaveLength(3)
    const drill = v.cards.find((c) => c.kind === 'drill')!
    expect(drill.lane).toBe(v.lanes[0].id)
    const inner = v.nodes.filter((n) => n.card === drill.id)
    expect(inner.length).toBeGreaterThan(7)
    expect(inner.every((n) => n.lane === v.lanes[0].id)).toBe(true)
  })

  it('派发连线：派发的步骤在收起的栏里时从那一栏出发，展开后从步骤出发', () => {
    const { project, sid } = parentCase
    const closed = buildLineView(project, sid, emptyState(), ON)
    expect(closed.links.map((l) => l.src)).toEqual([closed.lanes[1].id])
    const v = buildLineView(project, sid, open(closed, 1), ON)
    expect(v.links.map((l) => l.src)).toEqual([v.nodes.find((n) => n.title === '派发子任务')!.id])
  })

  it('全部展开把栏也打开', () => {
    const all = expandAllState(transfer, T, emptyState(), ON)
    const v = buildLineView(transfer, T, all, ON)
    expect(v.lanes.every((l) => l.expanded)).toBe(true)
    expect(v.nodes.length).toBe(buildLineView(transfer, T, expandAllState(transfer, T)).nodes.length)
    const every = expandEverythingState(transfer, T, emptyState(), 60, ON).state
    expect(buildLineView(transfer, T, every, ON).lanes.every((l) => l.expanded)).toBe(true)
    // 不开分栏时"全部展开"不动栏
    expect(expandAllState(transfer, T).stages).toEqual({})
  })
})
