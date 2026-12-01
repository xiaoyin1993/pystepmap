<script setup lang="ts">
// 栏：分栏的任务卡片里一个阶段一栏。这里画栏的色带和栏头（两位序号、阶段名、展开 / 收起）；栏里的节点、连线由画布
// 另外画在它上面。色带自己不接鼠标（拖画布、点空白处取消选择照常），只有栏头能点：展开 / 收起这一栏。
import { computed } from 'vue'
import { laneHeaderText } from '../../graph'
import { toggleLane } from '../../state'
import type { LaneData } from './types'

defineOptions({ inheritAttrs: false })
const props = defineProps<{ data: LaneData }>()
const l = computed(() => props.data.lane)
const text = computed(() => laneHeaderText(l.value))
const no = computed(() => text.value.slice(0, 2))
const action = computed(() => (l.value.expanded ? '收起' : '展开'))
</script>

<template>
  <div class="fm-lane" :class="{ open: l.expanded }" :style="{ width: `${data.width}px`, height: `${data.height}px` }">
    <button
      class="lane-head"
      data-tip-skip
      :aria-expanded="l.expanded"
      :aria-label="`${action}这一栏：${l.title}`"
      :title="`${l.title}（${l.summary.nodes} 个节点${l.source === 'comment' ? '，栏名来自代码里的阶段注释' : ''}）：点一下${action}`"
      @click.stop="toggleLane(l)"
    >
      <span class="no">{{ no }}</span>
      <span class="nm">{{ l.title }}</span>
      <span class="tg">{{ action }} {{ l.expanded ? '▾' : '▸' }}</span>
    </button>
  </div>
</template>
