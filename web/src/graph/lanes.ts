// 分栏：一个函数的流程按阶段（图里的 stages，引擎按空行或阶段注释切出来）分成几栏，一栏一个大步骤。
// 这里只管"哪个函数分栏、节点归哪一栏、折叠区域怎么按栏截断"，都是纯函数；栏的视图在 viewmodel.ts，排版在 lanelayout.ts。
import type { FoldRegion, FunctionAnalysis } from './collapse'
import type { FunctionGraph, GraphNode } from './types'

/**
 * 这个函数画成任务卡片时分不分栏：有两个以上的阶段就分。没有节点数的门槛——同样开着分栏，不该有的线变、有的线不变；
 * 切不出两段的（只有一步的函数）自然不分。
 */
export function laneEligible(fn: FunctionGraph, lanesOn: boolean): boolean {
  return lanesOn && (fn.stages?.length ?? 0) >= 2
}

/**
 * 节点归第几栏：行号落在哪一段；早于第一段的（只下探了一层的 with 自己的步骤）归第一栏，晚于最后一段的归最后一栏。
 * 开始、未捕获异常退出放第一栏，执行到函数末尾放最后一栏。
 */
export function stageIndexOf(fn: FunctionGraph, n: GraphNode): number {
  const stages = fn.stages ?? []
  const last = stages.length - 1
  if (n.sid === 'end:implicit') return last
  if (n.sid === 'start' || n.sid === 'end:uncaught') return 0
  for (let i = last; i > 0; i--) if (n.line >= stages[i].line) return i
  return 0
}

export const laneId = (cardId: string, index: number): string => `${cardId}/s${index}`

/**
 * 分栏的卡片用的折叠区域：每个区域只留和它的入口（第一个成员）同一栏的节点——区域是按"只有经过入口才能到达"算的，
 * 不看语句边界，可能把后面几个阶段的节点都算进去；截断后不到两个节点的不成立。默认都展开（栏已经把细节收起来了）。
 */
export function laneFolds(a: FunctionAnalysis, stageOf: Map<string, number>): FoldRegion[] {
  const kept = new Map<string, FoldRegion>()
  for (const f of a.folds) {
    const lane = stageOf.get(f.members[0])
    const members = f.members.filter((m) => stageOf.get(m) === lane)
    if (members.length < 2) continue
    kept.set(f.key, { ...f, members, defaultCollapsed: false })
  }
  const byKey = new Map(a.folds.map((f) => [f.key, f]))
  for (const f of kept.values()) {
    // 外层：往上找最近的、留下来了并且在同一栏的区域
    let p = f.parent
    while (p !== null && !(kept.has(p) && stageOf.get(kept.get(p)!.members[0]) === stageOf.get(f.members[0]))) {
      p = byKey.get(p)?.parent ?? null
    }
    f.parent = p
  }
  return [...kept.values()]
}
