import { readFileSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { ifelseCase, parentCase, sideCase, skipCase } from './fixtures/lanes'
import { mini, miniLine } from './fixtures/mini'
import { METRICS, layoutLineView, stageCardId, stageCardSize, type Box, type Positioned, type PositionedBox } from './layout'
import { parseProject, type ProjectGraph } from './types'
import { buildLineView, emptyState, expandAllState, setOpen, type LineView, type ViewState } from './viewmodel'

const transfer: ProjectGraph = parseProject(JSON.parse(readFileSync(new URL('./fixtures/transfer.json', import.meta.url), 'utf8')))
const T = transfer.lines[0].sid
const ON = { lanes: true }
const M = METRICS.lane

const hit = (a: Box, b: Box) => a.x < b.x + b.width - 0.5 && b.x < a.x + a.width - 0.5 && a.y < b.y + b.height - 0.5 && b.y < a.y + a.height - 0.5
const inside = (a: Box, b: Box) => a.x >= b.x - 0.5 && a.y >= b.y - 0.5 && a.x + a.width <= b.x + b.width + 0.5 && a.y + a.height <= b.y + b.height + 0.5
/** 同一层的方框两两不相交：栏和栏；每一栏里直接放着的东西；钻入卡片里的东西 */
function expectNoOverlap(v: LineView, p: Positioned) {
  const laneOf = new Map<string, string | null>([...v.nodes.map((n) => [n.id, n.lane] as const), ...v.folds.map((f) => [f.id, f.lane] as const), ...v.cards.map((c) => [c.id, c.lane] as const)])
  const groups = new Map<string, PositionedBox[]>()
  for (const b of Object.values(p.boxes)) {
    const key = b.kind === 'lane' ? `lanes:${b.parent}` : b.kind === 'stage' ? `in:${b.parent}` : `${b.parent}|${laneOf.get(b.id) ?? ''}`
    groups.set(key, [...(groups.get(key) ?? []), b])
  }
  for (const list of groups.values()) {
    for (let i = 0; i < list.length; i++) for (let j = i + 1; j < list.length; j++) expect(hit(list[i], list[j]), `${list[i].id} 和 ${list[j].id} 重叠`).toBe(false)
  }
}
const orthogonal = (pts: { x: number; y: number }[]) => pts.slice(1).every((q, i) => Math.abs(q.x - pts[i].x) < 0.01 || Math.abs(q.y - pts[i].y) < 0.01)
const open = (v: LineView, ...idx: number[]): ViewState => idx.reduce((s, i) => setOpen(s, 'stages', v.lanes[i].id, true), emptyState())
const lanesOf = (v: LineView, p: Positioned) => v.lanes.map((l) => p.boxes[l.id])

describe('分栏的排版', () => {
  it('全部收起：7 栏等宽等高、顶部对齐、间隔一样；每栏一张摘要卡片；6 条线都是一条水平的直线', async () => {
    const v = buildLineView(transfer, T, emptyState(), ON)
    const p = await layoutLineView(v)
    const bands = lanesOf(v, p)
    expect(bands.map((b) => b.kind)).toEqual(Array(7).fill('lane'))
    expect(new Set(bands.map((b) => b.width))).toEqual(new Set([M.minWidth]))
    expect(new Set(bands.map((b) => b.y)).size).toBe(1)
    expect(new Set(bands.map((b) => b.height)).size).toBe(1)
    bands.slice(1).forEach((b, i) => expect(b.x - (bands[i].x + bands[i].width)).toBe(M.gap))
    const card = p.boxes[v.cards[0].id]
    for (const [i, l] of v.lanes.entries()) {
      const s = p.boxes[stageCardId(l.id)]
      expect([s.kind, s.parent, s.width, s.height]).toEqual(['stage', l.id, stageCardSize().width, stageCardSize().height])
      expect(inside(s, bands[i])).toBe(true)
      expect(s.y - bands[i].y).toBe(M.pad + M.head + M.bodyTop)
      expect(inside(bands[i], card)).toBe(true)
    }
    expect(v.edges).toHaveLength(6)
    for (const [i, e] of v.edges.entries()) {
      const pts = p.edges[e.id].points
      const [a, b] = [p.boxes[stageCardId(v.lanes[i].id)], p.boxes[stageCardId(v.lanes[i + 1].id)]]
      expect(pts).toEqual([{ x: a.x + a.width, y: a.y + a.height / 2 }, { x: b.x, y: b.y + b.height / 2 }])
      expect(pts[0].y).toBe(pts[1].y)
    }
    expectNoOverlap(v, p)
  })

  it('展开一栏：节点都在这一栏里，自上而下；栏仍然等高、顶部对齐', async () => {
    const base = buildLineView(transfer, T, emptyState(), ON)
    const v = buildLineView(transfer, T, open(base, 1), ON)
    const p = await layoutLineView(v)
    const bands = lanesOf(v, p)
    for (const n of v.nodes) {
      expect(inside(p.boxes[n.id], bands[1]), n.title).toBe(true)
      expect(p.boxes[n.id].parent).toBe(v.cards[0].id)
    }
    const y = (t: string) => p.boxes[v.nodes.find((n) => n.title === t)!.id].y
    expect(y('参数校验')).toBeLessThan(y('参数不合法？'))
    expect(y('参数不合法？')).toBeLessThan(y('拒绝并说明原因'))
    expect(y('拒绝并说明原因')).toBeLessThan(y('参数不合法，已拒绝'))
    expect(bands[1].width).toBeGreaterThanOrEqual(M.minWidth)
    expect(new Set(bands.map((b) => b.y)).size).toBe(1)
    expect(new Set(bands.map((b) => b.height)).size).toBe(1)
    expect(p.boxes[stageCardId(v.lanes[1].id)]).toBeUndefined()
    // 栏里的线照旧是折线，且都在这一栏里
    for (const e of v.edges.filter((x) => !x.cross)) {
      expect(orthogonal(p.edges[e.id].points)).toBe(true)
      for (const pt of p.edges[e.id].points) expect(inside({ ...pt, width: 0, height: 0 }, bands[1])).toBe(true)
    }
    expectNoOverlap(v, p)
  })

  it('跨栏连线：出源节点的右边，在两栏之间的空隙里竖直走到终点的高度，进终点的左边；标签贴着第一段', async () => {
    const base = buildLineView(transfer, T, emptyState(), ON)
    const v = buildLineView(transfer, T, open(base, 1), ON)
    const p = await layoutLineView(v)
    const bands = lanesOf(v, p)
    const cond = v.nodes.find((n) => n.title === '参数不合法？')!
    const e = v.edges.find((x) => x.src === cond.id && x.dst === v.lanes[2].id)!
    const { points, label } = p.edges[e.id]
    const [s, d] = [p.boxes[cond.id], p.boxes[stageCardId(v.lanes[2].id)]]
    expect(points[0]).toEqual({ x: s.x + s.width, y: s.y + s.height / 2 })
    expect(points[points.length - 1]).toEqual({ x: d.x, y: d.y + d.height / 2 })
    expect(orthogonal(points)).toBe(true)
    expect(points).toHaveLength(4)
    expect(points[1].x).toBe(points[2].x)
    expect(points[1].x).toBeGreaterThan(bands[1].x + bands[1].width)
    expect(points[1].x).toBeLessThan(bands[2].x)
    expect(e.label).toBe('否')
    expect(label).not.toBeNull()
    expect(label!.x).toBeGreaterThanOrEqual(points[0].x)
    expect(label!.y + label!.height).toBeLessThanOrEqual(points[0].y)
    for (const b of Object.values(p.boxes)) if (b.kind === 'node' || b.kind === 'stage' || b.kind === 'fold') expect(hit(label!, b), b.id).toBe(false)
  })

  it('同一个空隙里的两条线竖直段不重叠', async () => {
    const { project, sid } = ifelseCase
    const base = buildLineView(project, sid, emptyState(), ON)
    const v = buildLineView(project, sid, open(base, 0), ON)
    const p = await layoutLineView(v)
    const two = v.edges.filter((e) => e.cross && e.dst === v.lanes[1].id)
    expect(two).toHaveLength(2)
    // 空隙里的竖直段：进终点之前的那一段（左边那个分支的线先绕开右边的节点，拐点更多）
    const xs = two.map((e) => p.edges[e.id].points.at(-2)!.x)
    expect(Math.abs(xs[0] - xs[1])).toBeGreaterThanOrEqual(M.slot)
    const bands = lanesOf(v, p)
    for (const x of xs) {
      expect(x).toBeGreaterThan(bands[0].x + bands[0].width)
      expect(x).toBeLessThan(bands[1].x)
    }
  })

  it('跨过一栏的线走栏头下面的通道，不碰中间那一栏里的方框', async () => {
    const { project, sid } = skipCase
    const all = expandAllState(project, sid, emptyState(), ON)
    const v = buildLineView(project, sid, all, ON)
    const p = await layoutLineView(v)
    const bands = lanesOf(v, p)
    const id = (t: string) => v.nodes.find((n) => n.title === t)!.id
    const e = v.edges.find((x) => x.src === id('甲三') && x.dst === id('乙一'))!
    expect(e.cross).toBe(true)
    const pts = p.edges[e.id].points
    expect(orthogonal(pts)).toBe(true)
    expect(pts).toHaveLength(6)
    const cy = pts[2].y
    expect(pts[3].y).toBe(cy)
    const middle = Object.values(p.boxes).filter((b) => b.kind !== 'lane' && b.kind !== 'card' && inside(b, bands[1]))
    expect(middle.length).toBeGreaterThan(0)
    expect(cy).toBeGreaterThan(bands[1].y + M.pad + M.head)
    expect(cy).toBeLessThan(Math.min(...middle.map((b) => b.y)))
    // 每一段都不穿过中间那一栏里的方框
    for (let i = 1; i < pts.length; i++) {
      const seg = { x: Math.min(pts[i - 1].x, pts[i].x), y: Math.min(pts[i - 1].y, pts[i].y), width: Math.abs(pts[i].x - pts[i - 1].x) || 1, height: Math.abs(pts[i].y - pts[i - 1].y) || 1 }
      for (const b of middle) expect(hit(seg, b), b.id).toBe(false)
    }
    // 竖直段在栏之间的空隙里
    expect(pts[1].x).toBeGreaterThan(bands[0].x + bands[0].width)
    expect(pts[1].x).toBeLessThan(bands[1].x)
    expect(pts[4].x).toBeGreaterThan(bands[1].x + bands[1].width)
    expect(pts[4].x).toBeLessThan(bands[2].x)
    expectNoOverlap(v, p)
  })

  it('栏里钻入了一个函数：这一栏被撑宽，后面的栏右移，互不重叠', async () => {
    const { project, sid } = ifelseCase
    const base = buildLineView(project, sid, emptyState(), ON)
    const s0 = open(base, 0)
    const before = await layoutLineView(buildLineView(project, sid, s0, ON))
    const step = buildLineView(project, sid, s0, ON).nodes.find((n) => n.title === '准备数据')!
    const v = buildLineView(project, sid, setOpen(s0, 'drills', step.drills[0].id, true), ON)
    const p = await layoutLineView(v)
    const bands = lanesOf(v, p)
    const drill = v.cards.find((c) => c.kind === 'drill')!
    expect(inside(p.boxes[drill.id], bands[0])).toBe(true)
    for (const n of v.nodes.filter((x) => x.card === drill.id)) expect(inside(p.boxes[n.id], p.boxes[drill.id]), n.title).toBe(true)
    expect(bands[0].height).toBeGreaterThan(before.boxes[v.lanes[0].id].height)
    expect(bands[0].width).toBeGreaterThanOrEqual(p.boxes[drill.id].width + 2 * M.pad)
    expect(bands[1].x).toBeGreaterThanOrEqual(bands[0].x + bands[0].width + M.gap)
    expectNoOverlap(v, p)
  })

  it('派发子任务：子任务卡片在分栏的卡片下方；派发连线从派发的步骤（栏收起时从摘要卡片）出发，沿所在栏往下，不进别的栏', async () => {
    const { project, sid } = parentCase
    for (const expanded of [false, true]) {
      const base = buildLineView(project, sid, emptyState(), ON)
      const v = buildLineView(project, sid, expanded ? open(base, 1) : emptyState(), ON)
      const p = await layoutLineView(v)
      const [parent, child] = [p.boxes[v.cards[0].id], p.boxes[v.cards[1].id]]
      expect(child.y).toBeGreaterThanOrEqual(parent.y + parent.height)
      const link = v.links[0]
      const pts = p.edges[link.id].points
      const src = expanded ? p.boxes[link.src] : p.boxes[stageCardId(link.src)]
      expect(pts[0]).toEqual({ x: src.x + src.width, y: src.y + src.height / 2 })
      expect(orthogonal(pts)).toBe(true)
      const bands = lanesOf(v, p)
      for (const pt of pts) {
        expect(inside({ ...pt, width: 0, height: 0 }, bands[0])).toBe(false)
        expect(inside({ ...pt, width: 0, height: 0 }, bands[2])).toBe(false)
      }
      const end = pts[pts.length - 1]
      expect(end.y).toBeCloseTo(child.y, 0)
      expectNoOverlap(v, p)
    }
  })

  it('画布的尺寸包住所有方框和连线', async () => {
    const v = buildLineView(transfer, T, expandAllState(transfer, T, emptyState(), ON), ON)
    const p = await layoutLineView(v)
    for (const b of Object.values(p.boxes)) {
      expect(b.x + b.width).toBeLessThanOrEqual(p.width)
      expect(b.y + b.height).toBeLessThanOrEqual(p.height)
      expect(Math.min(b.x, b.y)).toBeGreaterThanOrEqual(0)
    }
    for (const e of Object.values(p.edges)) for (const pt of e.points) expect(pt.x <= p.width && pt.y <= p.height && pt.x >= 0 && pt.y >= 0).toBe(true)
    expect(Object.keys(p.edges).sort()).toEqual(v.edges.map((e) => e.id).sort())
    expect(Object.values(p.boxes).filter((b) => b.kind === 'node')).toHaveLength(v.nodes.length)
    expectNoOverlap(v, p)
  })

  it('不够格的卡片：开着分栏和关着排出来一样', async () => {
    const off = await layoutLineView(buildLineView(mini, miniLine.sid))
    const on = await layoutLineView(buildLineView(mini, miniLine.sid, emptyState(), ON))
    expect(on).toEqual(off)
  })

  /** 每条连线、派发连线的每一段都不穿过节点、折叠占位、摘要卡片（自己两头的除外） */
  function expectEdgesAvoidBoxes(v: LineView, p: Positioned) {
    const solid = Object.values(p.boxes).filter((b) => b.kind === 'node' || b.kind === 'fold' || b.kind === 'stage')
    const endsOf = new Map<string, string[]>([...v.edges, ...v.links].map((e) => [e.id, [e.src, e.dst, stageCardId(e.src), stageCardId(e.dst)]]))
    for (const [id, e] of Object.entries(p.edges)) {
      const own = endsOf.get(id) ?? []
      for (let i = 1; i < e.points.length; i++) {
        const [a, b] = [e.points[i - 1], e.points[i]]
        const seg = { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), width: Math.abs(b.x - a.x) || 1, height: Math.abs(b.y - a.y) || 1 }
        for (const box of solid) if (!own.includes(box.id)) expect(hit(seg, box), `${id} 穿过 ${box.id}`).toBe(false)
      }
    }
  }

  it('跨栏的线不横穿同一栏里右边的节点：两个分支都接着往后走时，左边那个分支的线绕开右边的', async () => {
    const { project, sid } = ifelseCase
    const v = buildLineView(project, sid, expandAllState(project, sid, emptyState(), ON), ON)
    const p = await layoutLineView(v)
    expectEdgesAvoidBoxes(v, p)
    for (const e of v.edges.filter((x) => x.cross)) expect(orthogonal(p.edges[e.id].points)).toBe(true)
    // 线都在卡片里，栏包得住绕下去的线
    const bands = lanesOf(v, p)
    for (const e of v.edges.filter((x) => x.cross)) for (const pt of p.edges[e.id].points) expect(pt.y).toBeLessThan(bands[0].y + bands[0].height)
    expectNoOverlap(v, p)
  })

  it('派发连线不横穿同一栏里右边的节点', async () => {
    const { project, sid } = sideCase
    const v = buildLineView(project, sid, expandAllState(project, sid, emptyState(), ON), ON)
    const p = await layoutLineView(v)
    expect(v.links).toHaveLength(1)
    expectEdgesAvoidBoxes(v, p)
    expect(orthogonal(p.edges[v.links[0].id].points)).toBe(true)
  })
})
