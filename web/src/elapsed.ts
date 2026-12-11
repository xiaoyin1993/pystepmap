// 正在跑的测试已用了多久、还要多久（运行面板、顶栏的"运行全部测试"共用）：上次查到的秒数加上之后本机走过的，两次查询之间每秒
// 自己走一下；查不到（正在退避重试）时停在上次查到的。只能在组件的 setup 里用（卸载时停掉计时器）。

import { computed, onBeforeUnmount, ref, watch, type ComputedRef } from 'vue'
import { running, runningAt, runningScope, runningUnknown, runs } from './runstate'
import { referenceSeconds, remainingText, runningRemaining, secondsText } from './runview'

/** 估剩余时间参照的上次用时（秒）：按正在跑的是全部还是一条线挑；没有时 null */
export const runningReference = computed(() => referenceSeconds(runs.value, runningScope.value))

/** 上次查到之后本机走过的秒数，在跑时每秒更新 */
function useSince(): ComputedRef<number> {
  const now = ref(Date.now())
  let ticker: ReturnType<typeof setInterval> | undefined
  watch(
    running,
    (r) => {
      clearInterval(ticker)
      if (r) ticker = setInterval(() => (now.value = Date.now()), 1000)
    },
    { immediate: true },
  )
  onBeforeUnmount(() => clearInterval(ticker))
  return computed(() => (runningUnknown.value ? 0 : Math.max(0, (now.value - runningAt.value) / 1000)))
}

/** "12 秒"、"2 分 5 秒"；没在跑时空串 */
export function useElapsed(): ComputedRef<string> {
  const since = useSince()
  return computed(() => {
    const r = running.value
    if (!r) return ''
    return secondsText(Math.max(0, r.seconds + since.value)).replace(/\.\d 秒$/, ' 秒')
  })
}

/** "约还要 3 分"、"快好了"；不在测试命令阶段、估不出来时空串 */
export function useRemaining(): ComputedRef<string> {
  const since = useSince()
  return computed(() => remainingText(runningRemaining(running.value, since.value, runningReference.value)))
}
