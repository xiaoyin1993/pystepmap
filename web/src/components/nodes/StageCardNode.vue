<script setup lang="ts">
// 收起的栏的摘要卡片：这一栏第一个节点的标题和函数名、几个节点、以什么结局收尾，右下角"展开"。点一下展开这一栏。
// 和折叠占位一样把里面的情况标在外面：和对比基准比有几处变化（右上角的数、外圈）；运行路径页签里选中的测试走没走过
// （左边蓝色竖条 / 变暗）、失败是不是停在里面（红圈）、里面有几个没走到的结局（state.ts 的 marks、runstate.ts 的
// canvasRunMarks，按栏的 id 记）。
import { computed } from 'vue'
import { NTooltip } from 'naive-ui'
import { canvasMoving, marks, selection, toggleLane } from '../../state'
import { canvasRunMarks } from '../../runstate'
import { runNodeClasses, uncoveredCountText } from '../../runview'
import { END_COLOR, END_NAME } from '../../theme'
import type { LaneData } from './types'

defineOptions({ inheritAttrs: false })
const props = defineProps<{ data: LaneData }>()
const l = computed(() => props.data.lane)
const ends = computed(() => l.value.summary.endKinds.map((k) => ({ kind: k, text: `${END_NAME[k]}收尾`, color: END_COLOR[k] })))
/** 圆点的颜色：有正常结局的栏是绿的（主线在这里走完），别的是任务蓝 */
const tone = computed(() => (l.value.summary.endKinds.includes('ok') ? 'ok' : 'step'))
const inside = computed(() => marks.value.counts.get(l.value.id) ?? 0)
const mark = computed(() => marks.value.nodes.get(l.value.id) ?? null)
const runCls = computed(() => runNodeClasses(canvasRunMarks.value, l.value.id, 'fold'))
const uncInside = computed(() => canvasRunMarks.value.uncoveredInside.get(l.value.id) ?? null)
</script>

<template>
  <div class="fm-stage-box" :class="[runCls, mark ? `mark-${mark}` : '', { 'has-change': inside > 0 }]" :style="{ width: `${data.width}px`, height: `${data.height}px` }">
    <n-tooltip :delay="300" placement="right" :disabled="canvasMoving" :style="{ maxWidth: '420px' }">
      <template #trigger>
        <div
          class="fm-leaf fm-stage"
          :class="[`tone-${tone}`, { selected: selection?.id === l.id }]"
          role="button"
          :aria-label="`展开这一栏：${l.title}`"
          tabindex="0"
          @click="toggleLane(l)"
          @keydown.enter.self="toggleLane(l)"
        >
          <span class="dot" />
          <div class="title">{{ l.first.title }}</div>
          <div class="sub">{{ l.first.subtitle }}</div>
          <div class="row">
            <span class="pill count">{{ l.summary.nodes }} 个节点</span>
            <span v-for="e in ends" :key="e.kind" class="pill" :style="{ '--tc': e.color }">{{ e.text }}</span>
          </div>
          <span class="more">▸ 展开</span>
        </div>
      </template>
      <div class="fold-tip">
        <b>{{ l.title }}</b>
        <div>{{ l.summary.nodes }} 个节点</div>
        <div v-if="l.summary.ends.length">
          结局：
          <span v-for="(e, i) in l.summary.ends" :key="i">
            <span :style="{ color: e.kind ? END_COLOR[e.kind] : undefined }">{{ e.title }}</span
            ><span v-if="e.kind">（{{ END_NAME[e.kind] }}）</span><span v-if="i < l.summary.ends.length - 1">、</span>
          </span>
        </div>
        <div v-if="inside" class="tip-diff">里面有 {{ inside }} 处和对比基准不一样</div>
        <div v-if="runCls.includes('run-inside')" class="tip-run">选中的测试走过里面的节点</div>
        <div v-if="runCls.includes('run-stop')" class="tip-stop">失败的测试停在里面</div>
        <div v-if="uncInside" :class="uncInside.certain ? 'tip-stop' : 'tip-run'">{{ uncoveredCountText(uncInside, 'inside') }}</div>
        <div class="tip-hint">点击展开这一栏</div>
      </div>
    </n-tooltip>
    <span v-if="inside" class="fm-count at-corner" data-tip-skip :title="`里面有 ${inside} 处变化，点开看`" @click="toggleLane(l)">{{ inside }}</span>
    <span
      v-if="uncInside"
      class="fm-run-unc"
      :class="{ unsure: !uncInside.certain }"
      data-tip-skip
      :title="uncoveredCountText(uncInside, 'inside')"
      @click="toggleLane(l)"
      >{{ uncInside.certain || uncInside.uncertain }}</span
    >
  </div>
</template>
