// 分栏的排版：视图里有栏（LineView.lanes）时用。三遍：
// 1. 每一栏：展开的栏，把它的节点、栏内连线、折叠占位、嵌在里面的钻入卡片切成一个小视图，交给不分栏的排法（自上而下，
//    分支左右、主线拉直照旧），得到这一栏内容的相对位置和大小；收起的栏的内容是一张摘要卡片。
// 2. 并排：栏从左到右摆开，等高、顶部对齐，栏之间留走线的空隙；跨栏的连线自己画——出源头的右边，到空隙里竖直走到
//    终点的高度，进终点的左边；跨过一栏的从栏头下面的通道走，不穿过中间的栏。
// 3. 顶层：分栏的卡片当成定好尺寸的盒子，和别的任务卡片一起再排一次；从栏里出发的派发连线沿所在栏的右内边往下，
//    出卡片的下边，接上顶层排出来的那条线。
import {
  METRICS,
  cardHeaderHeight,
  cardHeaderWidth,
  labelSize,
  layoutPlain,
  stageCardId,
  stageCardSize,
  type Box,
  type Point,
  type Positioned,
  type PositionedBox,
  type PositionedEdge,
  type Size,
} from './layout'
import type { CardView, EdgeView, LaneView, LineView } from './viewmodel'

interface Content {
  boxes: PositionedBox[]
  edges: PositionedEdge[]
  width: number
  height: number
}

const shift = (pts: Point[], dx: number, dy: number): Point[] => pts.map((p) => ({ x: p.x + dx, y: p.y + dy }))
const shiftBox = <T extends Box>(b: T, dx: number, dy: number): T => ({ ...b, x: b.x + dx, y: b.y + dy })

/** 每个画布元素（节点、折叠占位、卡片、栏）所在的顶层任务卡片、所在的栏。 */
function owners(view: LineView): { root: Map<string, string>; lane: Map<string, string | null> } {
  const cardById = new Map(view.cards.map((c) => [c.id, c]))
  const rootOf = (id: string): string => {
    let c = cardById.get(id)!
    while (c.parent !== null) c = cardById.get(c.parent)!
    return c.id
  }
  const root = new Map<string, string>()
  const lane = new Map<string, string | null>()
  for (const c of view.cards) {
    root.set(c.id, rootOf(c.id))
    lane.set(c.id, c.lane)
  }
  for (const n of view.nodes) {
    root.set(n.id, rootOf(n.card))
    lane.set(n.id, n.lane)
  }
  for (const f of view.folds) {
    root.set(f.id, rootOf(f.card))
    lane.set(f.id, f.lane)
  }
  for (const l of view.lanes) {
    root.set(l.id, l.card)
    lane.set(l.id, l.id)
  }
  return { root, lane }
}

/** 第 1 遍：一栏展开的内容，左上角在 (0, 0)。 */
async function laneContent(view: LineView, lane: LaneView, card: CardView, laneOf: Map<string, string | null>): Promise<Content> {
  const inLane = (id: string) => laneOf.get(id) === lane.id
  // 这一栏当成一张卡片：原来直接放在任务卡片里的东西改放到它里面
  const host = (id: string) => (id === card.id ? lane.id : id)
  const slice: LineView = {
    line: view.line,
    cards: [
      { ...card, id: lane.id, expanded: true, parent: null, lane: null },
      ...view.cards.filter((c) => c.kind === 'drill' && inLane(c.id)).map((c) => ({ ...c, parent: host(c.parent!) })),
    ],
    nodes: view.nodes.filter((n) => inLane(n.id)).map((n) => ({ ...n, card: host(n.card) })),
    folds: view.folds.filter((f) => inLane(f.id)).map((f) => ({ ...f, card: host(f.card) })),
    edges: view.edges.filter((e) => !e.cross && inLane(e.src) && inLane(e.dst)).map((e) => ({ ...e, card: host(e.card) })),
    links: [],
    lanes: [],
  }
  const p = await layoutPlain(slice)
  const boxes = Object.values(p.boxes).filter((b) => b.id !== lane.id)
  const edges = Object.values(p.edges)
  let [x0, y0, x1, y1] = [Infinity, Infinity, 0, 0]
  const grow = (b: Box) => {
    x0 = Math.min(x0, b.x)
    y0 = Math.min(y0, b.y)
    x1 = Math.max(x1, b.x + b.width)
    y1 = Math.max(y1, b.y + b.height)
  }
  boxes.forEach(grow)
  for (const e of edges) {
    for (const pt of e.points) grow({ ...pt, width: 0, height: 0 })
    if (e.label) grow(e.label)
  }
  if (!boxes.length) return { boxes: [], edges: [], width: 0, height: 0 }
  return {
    boxes: boxes.map((b) => ({ ...shiftBox(b, -x0, -y0), parent: b.parent === lane.id ? card.id : b.parent })),
    edges: edges.map((e) => ({ ...e, points: shift(e.points, -x0, -y0), label: e.label && shiftBox(e.label, -x0, -y0) })),
    width: x1 - x0,
    height: y1 - y0,
  }
}

/** 绕开时离方框多远 */
const CLEAR = 10

/**
 * 从方框 src 的右边出发、往右走到 toX 的开头几个点（最后一个点的 x 是 toX）。同一栏里右边同一高度上有别的方框时不
 * 横穿它：贴着 src 的右边往下，走到挡路的方框下面再往右。others：这一栏里的节点、折叠占位（不含 src）。
 */
function leaveRight(src: Box, others: Box[], toX: number): Point[] {
  const right = src.x + src.width
  const y = src.y + src.height / 2
  const inWay = (yy: number, x0: number) =>
    others.filter((b) => b.x < toX && b.x + b.width > x0 && yy > b.y - CLEAR / 2 && yy < b.y + b.height + CLEAR / 2)
  if (!inWay(y, right).length) return [{ x: right, y }, { x: toX, y }]
  const down = right + CLEAR
  let yy = y
  for (let i = 0; i < 50; i++) {
    const hit = inWay(yy, down)
    if (!hit.length) break
    yy = Math.max(...hit.map((b) => b.y + b.height)) + CLEAR
  }
  return [{ x: right, y }, { x: down, y }, { x: down, y: yy }, { x: toX, y: yy }]
}

/** 一栏里会挡路的方框：节点、折叠占位（钻入卡片里的也算，卡片本身不算） */
const solidIn = (boxes: Record<string, PositionedBox>, laneOf: Map<string, string | null>, lane: string | null, except: string): Box[] =>
  Object.values(boxes).filter((b) => (b.kind === 'node' || b.kind === 'fold') && b.id !== except && laneOf.get(b.id) === lane)

interface Placed {
  boxes: Record<string, PositionedBox>
  edges: Record<string, PositionedEdge>
  size: Size
  /** 每一栏的色带（相对卡片内容区的左上角） */
  lanes: Map<string, Box>
}

/** 连线的一头接在哪个方框上：节点、折叠占位、钻入卡片自己；收起的栏是它的摘要卡片。 */
const endBox = (boxes: Record<string, PositionedBox>, id: string): PositionedBox | undefined => boxes[id]?.kind === 'lane' ? boxes[stageCardId(id)] : boxes[id]

/** 第 1、2 遍：一张分栏的卡片里面（坐标相对卡片内容区的左上角）。 */
async function layoutCard(view: LineView, card: CardView, lanes: LaneView[], laneOf: Map<string, string | null>): Promise<Placed> {
  const m = METRICS.lane
  const index = new Map(lanes.map((l) => [l.id, l.index]))
  const contents = new Map<string, Content>()
  for (const l of lanes) {
    if (l.expanded) contents.set(l.id, await laneContent(view, l, card, laneOf))
    else {
      const size = stageCardSize(l)
      contents.set(l.id, {
        boxes: [{ id: stageCardId(l.id), kind: 'stage', parent: l.id, x: 0, y: 0, ...size }],
        edges: [],
        ...size,
      })
    }
  }
  const cross = view.edges.filter((e) => e.cross && index.has(laneOf.get(e.src) ?? '') && index.has(laneOf.get(e.dst) ?? ''))
  const laneIndex = (id: string) => index.get(laneOf.get(id)!)!
  /** 不是连到下一栏的线：从栏头下面的通道走 */
  const far = cross.filter((e) => laneIndex(e.dst) !== laneIndex(e.src) + 1)
  const top = m.pad + m.head + m.bodyTop + far.length * m.channel
  const height = Math.max(...lanes.map((l) => top + contents.get(l.id)!.height + m.pad))

  // 竖直方向先定下来（和栏的左右无关）：每条跨栏的线两头的高度
  const yIn = new Map<string, number>() // 画布元素 id → 中线的高度
  for (const l of lanes) for (const b of contents.get(l.id)!.boxes) yIn.set(b.id, top + b.y + b.height / 2)
  const boxId = (id: string) => (index.has(id) ? stageCardId(id) : id)
  const ends = (e: EdgeView) => ({ y1: yIn.get(boxId(e.src)) ?? top, y2: yIn.get(boxId(e.dst)) ?? top })

  // 每个空隙（第 g 栏和第 g + 1 栏之间；g = -1 是第一栏左边）里有几条竖直段：空隙至少放得下
  const inGap = new Map<number, { e: EdgeView; y: number }[]>()
  const use = (g: number, e: EdgeView, y: number) => {
    const list = inGap.get(g)
    if (list) list.push({ e, y })
    else inGap.set(g, [{ e, y }])
  }
  for (const e of cross) {
    const { y1, y2 } = ends(e)
    const [a, b] = [laneIndex(e.src), laneIndex(e.dst)]
    if (b === a + 1) {
      if (Math.abs(y1 - y2) > 0.5) use(a, e, y1)
    } else {
      use(a, e, y1)
      use(b - 1, e, y2 + 0.25) // 同一个空隙里出去的和进来的各占一格
    }
  }
  const gapWidth = (g: number) => Math.max(m.gap, 16 + (inGap.get(g)?.length ?? 0) * m.slot)

  // 左右：栏并排
  const boxes: Record<string, PositionedBox> = {}
  const edges: Record<string, PositionedEdge> = {}
  const bands = new Map<string, Box>()
  let x = inGap.has(-1) ? gapWidth(-1) : 0
  const gapLeft = new Map<number, number>([[-1, 0]])
  for (const l of lanes) {
    const c = contents.get(l.id)!
    const width = Math.max(m.minWidth, Math.ceil(c.width) + 2 * m.pad)
    const band = { x, y: 0, width, height }
    bands.set(l.id, band)
    boxes[l.id] = { id: l.id, kind: 'lane', parent: card.id, ...band }
    const dx = x + (width - c.width) / 2
    for (const b of c.boxes) boxes[b.id] = shiftBox(b, dx, top)
    for (const e of c.edges) edges[e.id] = { ...e, points: shift(e.points, dx, top), label: e.label && shiftBox(e.label, dx, top) }
    gapLeft.set(l.index, x + width)
    x += width + gapWidth(l.index)
  }
  const last = lanes[lanes.length - 1]
  const size = { width: gapLeft.get(last.index)!, height }

  // 空隙里竖直段的位置：按线的高度从上到下，从左到右一格一格排
  const slotX = new Map<string, number>() // `${连线 id}@${空隙}` → x
  for (const [g, list] of inGap) {
    list.sort((p, q) => p.y - q.y)
    const mid = gapLeft.get(g)! + gapWidth(g) / 2
    list.forEach((it, k) => slotX.set(`${it.e.id}@${g}`, mid + (k - (list.length - 1) / 2) * m.slot))
  }

  // 跨栏的线
  for (const e of cross) {
    const [s, d] = [endBox(boxes, e.src), endBox(boxes, e.dst)]
    if (!s || !d) continue
    const [a, b] = [laneIndex(e.src), laneIndex(e.dst)]
    const p1 = { x: s.x + s.width, y: s.y + s.height / 2 }
    const p2 = { x: d.x, y: d.y + d.height / 2 }
    // 出发：到空隙里的竖直段为止，不横穿同一栏里右边的方框
    const gapMid = gapLeft.get(a)! + gapWidth(a) / 2
    const out = (toX: number) => leaveRight(s, solidIn(boxes, laneOf, laneOf.get(e.src) ?? null, s.id), toX)
    let points: Point[]
    if (b === a + 1) {
      const mx = slotX.get(`${e.id}@${a}`)
      const head = out(mx ?? gapMid)
      const turn = head[head.length - 1]
      // 一条水平的直线就到：两头一样高、中间又没有东西挡着
      points = head.length === 2 && Math.abs(turn.y - p2.y) < 0.5 ? [p1, p2] : [...head, { x: turn.x, y: p2.y }, p2]
    } else {
      const cy = m.pad + m.head + 6 + far.indexOf(e) * m.channel + m.channel / 2
      const [g1, g2] = [slotX.get(`${e.id}@${a}`)!, slotX.get(`${e.id}@${b - 1}`)!]
      points = [...out(g1), { x: g1, y: cy }, { x: g2, y: cy }, { x: g2, y: p2.y }, p2]
    }
    points = points.filter((pt, i) => i === 0 || Math.abs(pt.x - points[i - 1].x) > 0.01 || Math.abs(pt.y - points[i - 1].y) > 0.01)
    let label: Box | null = null
    if (e.label) {
      const ls = labelSize(e.label)
      label = { x: p1.x + 3, y: p1.y - ls.height - 2, ...ls }
    }
    edges[e.id] = { id: e.id, kind: 'edge', points, label }
  }
  // 绕到下面去的线可能比栏里的方框还低：栏跟着加高，包住它
  let low = 0
  for (const e of cross) for (const pt of edges[e.id]?.points ?? []) low = Math.max(low, pt.y)
  if (low + m.pad > size.height) {
    size.height = Math.ceil(low + m.pad)
    for (const l of lanes) {
      boxes[l.id].height = size.height
      bands.get(l.id)!.height = size.height
    }
  }
  return { boxes, edges, size, lanes: bands }
}

/** 分栏的排版，见文件头。 */
export async function layoutLanes(view: LineView): Promise<Positioned> {
  const { root, lane: laneOf } = owners(view)
  const lanesByCard = new Map<string, LaneView[]>()
  for (const l of view.lanes) {
    const list = lanesByCard.get(l.card)
    if (list) list.push(l)
    else lanesByCard.set(l.card, [l])
  }
  const cardById = new Map(view.cards.map((c) => [c.id, c]))
  const inner = METRICS.card.inner
  const placed = new Map<string, Placed>()
  const fixed = new Map<string, Size>()
  for (const [cardId, lanes] of lanesByCard) {
    const card = cardById.get(cardId)!
    const p = await layoutCard(view, card, lanes, laneOf)
    placed.set(cardId, p)
    fixed.set(cardId, {
      width: Math.max(Math.ceil(p.size.width) + 2 * inner, cardHeaderWidth(card)),
      height: cardHeaderHeight() + Math.ceil(p.size.height) + 2 * inner,
    })
  }

  // 第 3 遍：顶层。分栏的卡片只是一个盒子，里面的东西不参加；从里面出发的派发连线先从卡片出发
  const laned = (id: string) => placed.has(root.get(id) ?? '')
  const top: LineView = {
    line: view.line,
    cards: view.cards.filter((c) => !laned(c.id) || placed.has(c.id)).map((c) => (placed.has(c.id) ? { ...c, expanded: false } : c)),
    nodes: view.nodes.filter((n) => !laned(n.id)),
    folds: view.folds.filter((f) => !laned(f.id)),
    edges: view.edges.filter((e) => !laned(e.card)),
    links: view.links.map((l) => (laned(l.src) ? { ...l, src: root.get(l.src)! } : l)),
    lanes: [],
  }
  const out = await layoutPlain(top, fixed)

  for (const [cardId, p] of placed) {
    const cb = out.boxes[cardId]
    const [dx, dy] = [cb.x + inner, cb.y + cardHeaderHeight() + inner]
    for (const b of Object.values(p.boxes)) out.boxes[b.id] = shiftBox(b, dx, dy)
    for (const e of Object.values(p.edges)) {
      out.edges[e.id] = { ...e, points: shift(e.points, dx, dy), label: e.label && shiftBox(e.label, dx, dy) }
    }
    // 派发连线的起点接回去：元素的右边 → 所在栏的右内边 → 往下到卡片下边之上 → 横到顶层那条线的起点
    for (const l of view.links) {
      const e = out.edges[l.id]
      if (root.get(l.src) !== cardId || !e || e.points.length === 0) continue
      const s = endBox(out.boxes, l.src)
      const band = out.boxes[laneOf.get(l.src) ?? '']
      if (!s || !band) continue
      const start = e.points[0]
      const rx = band.x + band.width - METRICS.lane.pad / 2
      const by = cb.y + cb.height - inner / 2
      const head = leaveRight(s, solidIn(out.boxes, laneOf, laneOf.get(l.src) ?? null, s.id), rx)
      e.points = [...head, { x: rx, y: by }, { x: start.x, y: by }, ...e.points]
    }
  }

  let [w, h] = [out.width, out.height]
  for (const b of Object.values(out.boxes)) {
    w = Math.max(w, b.x + b.width)
    h = Math.max(h, b.y + b.height)
  }
  for (const e of Object.values(out.edges)) {
    for (const pt of e.points) {
      w = Math.max(w, pt.x)
      h = Math.max(h, pt.y)
    }
    if (e.label) {
      w = Math.max(w, e.label.x + e.label.width)
      h = Math.max(h, e.label.y + e.label.height)
    }
  }
  return { ...out, width: Math.ceil(w), height: Math.ceil(h) }
}
