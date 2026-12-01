// 分栏的测试用图：带阶段（stages）的函数。节点 nX 的行号是 X（函数从第 0 行起），阶段按行号切。
import type { Stage } from '../types'
import { call, dispatch, fn, line, project, task, uncaught } from './builders'

const stages = (...spans: [title: string, line: number, end: number][]): Stage[] =>
  spans.map(([title, ln, end]) => ({ title, line: ln, end_line: end, source: 'auto' as const }))

export const LK = {
  ifelse: 'l.py::ifelse@0',
  helper: 'l.py::helper@0',
  skip: 'l.py::skip@0',
  span: 'l.py::span@0',
  parent: 'l.py::parent@0',
  child: 'l.py::child@0',
}

/** 被钻入的函数：自己也够分栏的条件（钻入卡片里不分栏） */
export const helper = fn(
  LK.helper,
  [
    ['n1', 'start', 'helper'],
    ['n2', 'step', '读一'], ['n3', 'step', '读二'], ['n4', 'step', '读三'], ['n5', 'step', '读四'],
    ['n7', 'step', '写一'], ['n8', 'step', '写二'], ['n9', 'step', '写三'],
    ['n10', 'end', '返回', { end: 'ok' }],
    uncaught('n11'),
  ],
  [['n1', 'n2', 'next'], ['n2', 'n3', 'next'], ['n3', 'n4', 'next'], ['n4', 'n5', 'next'], ['n5', 'n7', 'next'], ['n7', 'n8', 'next'], ['n8', 'n9', 'next'], ['n9', 'n10', 'next']],
  { title: '读写数据', stages: stages(['读', 2, 6], ['写', 7, 50]) },
)

/**
 * 三栏：准备（判断的两个分支都接着往后走：同一栏有两条线连到下一栏）→ 记账 → 收尾（执行到函数末尾）。
 * "准备数据"调用 helper（可以钻入）。
 */
export const ifelse = fn(
  LK.ifelse,
  [
    ['n1', 'start', '分两路'],
    ['n2', 'step', '准备数据', { calls: [call(LK.helper)] }],
    ['n3', 'cond', '大额？'],
    ['n4', 'step', '人工复核'],
    ['n5', 'step', '自动通过'],
    ['n7', 'step', '记账'],
    ['n8', 'step', '发通知'],
    ['n9', 'step', '归档'],
    ['n11', 'step', '清理'],
    ['n12', 'end', '执行到函数末尾', { sid: 'end:implicit', line: 0, end: 'ok' }],
    uncaught('n13'),
  ],
  [
    ['n1', 'n2', 'next'], ['n2', 'n3', 'next'], ['n3', 'n4', 'yes', '是'], ['n3', 'n5', 'no', '否'],
    ['n4', 'n7', 'next'], ['n5', 'n7', 'next'], ['n7', 'n8', 'next'], ['n8', 'n9', 'next'], ['n9', 'n11', 'next'], ['n11', 'n12', 'next'],
  ],
  { kind: 'task', title: '分两路', stages: stages(['准备数据', 2, 6], ['记账', 7, 10], ['清理', 11, 50]) },
)

/** try 体里没有节点、except 里有：上一个阶段的节点同时连到捕获节点和 try 之后的阶段（后一条跨过中间那一栏）。 */
export const skip = fn(
  LK.skip,
  [
    ['n1', 'start', '跨一栏'],
    ['n2', 'step', '甲一'], ['n3', 'step', '甲二'], ['n4', 'step', '甲三'],
    ['n6', 'catch', '出错了', { subtitle: 'except ValueError' }], ['n7', 'step', '处理错误'], ['n8', 'end', '失败', { end: 'failed' }],
    ['n10', 'step', '乙一'], ['n11', 'step', '乙二'], ['n12', 'end', '完成', { end: 'ok' }],
    uncaught('n13'),
  ],
  [
    ['n1', 'n2', 'next'], ['n2', 'n3', 'next'], ['n3', 'n4', 'next'], ['n4', 'n6', 'raise'], ['n4', 'n10', 'next'],
    ['n6', 'n7', 'next'], ['n7', 'n8', 'next'], ['n10', 'n11', 'next'], ['n11', 'n12', 'next'],
  ],
  { kind: 'task', title: '跨一栏', stages: stages(['甲一', 2, 5], ['出错了', 6, 9], ['乙一', 10, 50]) },
)

const spanNodes: Parameters<typeof fn>[1] = [
  ['n1', 'start', '捕获跨栏'],
  ['n2', 'step', '试一'], ['n3', 'step', '试二'], ['n4', 'end', '成功', { end: 'ok' }],
  ['n5', 'catch', '出错了', { subtitle: 'except ValueError' }], ['n6', 'step', '记录错误'],
  ['n8', 'step', '准备重试'], ['n9', 'step', '重试'],
  ['n11', 'step', '通知'], ['n12', 'end', '失败', { end: 'failed' }],
  uncaught('n13'),
]
const spanEdges: Parameters<typeof fn>[2] = [
  ['n1', 'n2', 'next'], ['n2', 'n3', 'next'], ['n3', 'n4', 'next'], ['n2', 'n5', 'raise'],
  ['n5', 'n6', 'next'], ['n6', 'n8', 'next'], ['n8', 'n9', 'next'], ['n9', 'n11', 'next'], ['n11', 'n12', 'next'],
]
/** try 里每条路径都返回，后面两个阶段只有经过 except 才能到：捕获的折叠区域本来会把它们都算进去。 */
export const span = fn(LK.span, spanNodes, spanEdges, {
  kind: 'task',
  title: '捕获跨栏',
  stages: stages(['试一', 2, 7], ['准备重试', 8, 10], ['通知', 11, 50]),
})
/** 同一张图，第一段只到捕获节点：截断后捕获的折叠只剩它自己 */
export const spanTight = fn(LK.span, spanNodes, spanEdges, {
  kind: 'task',
  title: '捕获跨栏',
  stages: stages(['试一', 2, 5], ['记录错误', 6, 10], ['通知', 11, 50]),
})

/** 分栏的任务派发子任务：派发的步骤在中间那一栏 */
export const child = fn(LK.child, [['n1', 'start', '子任务'], ['n2', 'step', '干活'], ['n3', 'end', '完成', { end: 'ok' }], uncaught('n4')], [['n1', 'n2', 'next'], ['n2', 'n3', 'next']], { kind: 'task', title: '子任务' })
export const parent = fn(
  LK.parent,
  [
    ['n1', 'start', '父任务'],
    ['n2', 'step', '一'], ['n3', 'step', '二'], ['n4', 'step', '三'],
    ['n6', 'step', '派发子任务', { calls: [dispatch(LK.child)] }], ['n7', 'step', '四'],
    ['n9', 'step', '五'], ['n10', 'step', '六'], ['n11', 'end', '完成', { end: 'ok' }],
    uncaught('n12'),
  ],
  [['n1', 'n2', 'next'], ['n2', 'n3', 'next'], ['n3', 'n4', 'next'], ['n4', 'n6', 'next'], ['n6', 'n7', 'next'], ['n7', 'n9', 'next'], ['n9', 'n10', 'next'], ['n10', 'n11', 'next']],
  { kind: 'task', title: '父任务', stages: stages(['一', 2, 5], ['派发子任务', 6, 8], ['五', 9, 50]) },
)

/** 派发的步骤在判断的"是"分支上，右边同一行是"否"分支的步骤：派发连线、跨栏的线都不能横穿右边那个 */
export const sideKey = 'l.py::side@0'
export const side = fn(
  sideKey,
  [
    ['n1', 'start', '旁边有人'],
    ['n2', 'step', '准备'], ['n3', 'cond', '要通知？'],
    ['n4', 'step', '派发子任务', { calls: [dispatch(LK.child)] }], ['n5', 'step', '不通知'],
    ['n7', 'step', '一'], ['n8', 'step', '二'], ['n9', 'step', '三'], ['n10', 'end', '完成', { end: 'ok' }],
    uncaught('n11'),
  ],
  [['n1', 'n2', 'next'], ['n2', 'n3', 'next'], ['n3', 'n4', 'yes', '是'], ['n3', 'n5', 'no', '否'], ['n4', 'n7', 'next'], ['n5', 'n7', 'next'], ['n7', 'n8', 'next'], ['n8', 'n9', 'next'], ['n9', 'n10', 'next']],
  { kind: 'task', title: '旁边有人', stages: stages(['准备', 2, 6], ['一', 7, 50]) },
)
const sideLine = line(task(sideKey, [task(LK.child)]), [side, child])
export const sideCase = { project: project([side, child], [sideLine]), sid: sideLine.sid }

const one = (f: ReturnType<typeof fn>, ...others: ReturnType<typeof fn>[]) => {
  const l = line(task(f.key), [f, ...others])
  return { project: project([f, ...others], [l]), sid: l.sid }
}
export const ifelseCase = one(ifelse, helper)
export const skipCase = one(skip)
export const spanCase = one(span)
export const spanTightCase = one(spanTight)
const parentLine = line(task(LK.parent, [task(LK.child)]), [parent, child])
export const parentCase = { project: project([parent, child], [parentLine]), sid: parentLine.sid }
