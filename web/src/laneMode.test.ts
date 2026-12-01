import { describe, expect, it } from 'vitest'
import { LANE_MODE_KEY, loadLaneMode, saveLaneMode } from './laneMode'

function memory() {
  const data = new Map<string, string>()
  return { data, getItem: (k: string) => data.get(k) ?? null, setItem: (k: string, v: string) => void data.set(k, v) }
}
const broken = {
  getItem: () => {
    throw new Error('不让读')
  },
  setItem: () => {
    throw new Error('不让写')
  },
}

describe('分栏 / 纵向的选择', () => {
  it('没存过时是分栏', () => {
    expect(loadLaneMode(memory())).toBe(true)
    expect(loadLaneMode(null)).toBe(true)
  })
  it('存了纵向再读是纵向，再存分栏读回分栏', () => {
    const s = memory()
    saveLaneMode(false, s)
    expect(s.data.get(LANE_MODE_KEY)).toBe('off')
    expect(loadLaneMode(s)).toBe(false)
    saveLaneMode(true, s)
    expect(loadLaneMode(s)).toBe(true)
  })
  it('存储读写抛错时：读回分栏，存不抛错', () => {
    expect(loadLaneMode(broken)).toBe(true)
    expect(() => saveLaneMode(false, broken)).not.toThrow()
    expect(() => saveLaneMode(false, null)).not.toThrow()
  })
})
