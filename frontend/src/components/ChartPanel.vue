<template>
  <div class="chart-panel">
    <div ref="chartEl" class="chart-body" :style="{ height }"></div>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount, watch } from 'vue'
import * as echarts from 'echarts'

// 通用 ECharts 容器：接收 option（饼图 / 柱状 / 桑基 / 折线等均可），负责初始化、更新与自适应。
const props = defineProps({
  option: { type: Object, default: () => ({}) },
  height: { type: String, default: '320px' },
  loading: { type: Boolean, default: false }
})

const chartEl = ref(null)
let chart = null

function render() {
  if (!chart && chartEl.value) {
    chart = echarts.init(chartEl.value)
  }
  if (chart && props.option && Object.keys(props.option).length) {
    chart.setOption(props.option, true)
  }
}

function resize() {
  if (chart) chart.resize()
}

onMounted(() => {
  render()
  window.addEventListener('resize', resize)
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', resize)
  if (chart) {
    chart.dispose()
    chart = null
  }
})

watch(() => props.option, render, { deep: true })
watch(
  () => props.loading,
  (v) => {
    if (!chart) return
    v ? chart.showLoading() : chart.hideLoading()
  }
)
</script>

<style scoped>
.chart-panel {
  width: 100%;
}

.chart-body {
  width: 100%;
}
</style>
