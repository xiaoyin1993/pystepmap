// 画布的排法：分栏（有阶段的任务卡片一栏一个大步骤，默认）还是纵向（所有节点自上而下排，和以前一样）。
// 选择记在浏览器里（localStorage 的 pystepmap.laneMode）；读不了、没存过时是分栏。纯函数，测试见 laneMode.test.ts。

export const LANE_MODE_KEY = 'pystepmap.laneMode'

/** 是不是分栏：没存过、读不了时 true */
export function loadLaneMode(storage: Pick<Storage, 'getItem'> | null = defaultStorage()): boolean {
  try {
    return storage?.getItem(LANE_MODE_KEY) !== 'off'
  } catch {
    return true
  }
}

export function saveLaneMode(on: boolean, storage: Pick<Storage, 'setItem'> | null = defaultStorage()): void {
  try {
    storage?.setItem(LANE_MODE_KEY, on ? 'on' : 'off')
  } catch {
    // 存不了（隐私模式、配额）：这次照样生效，只是下次打开不记得
  }
}

function defaultStorage(): Storage | null {
  try {
    return typeof localStorage === 'undefined' ? null : localStorage
  } catch {
    return null
  }
}
