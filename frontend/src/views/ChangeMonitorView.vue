<template>
  <div class="change-view">
    <div class="toolbar card">
      <div class="toolbar-item">
        <label>起始时相</label>
        <select v-model="fromEpoch">
          <option v-for="e in store.epochs" :key="e" :value="e">{{ e }}</option>
        </select>
      </div>
      <div class="toolbar-item">
        <label>结束时相</label>
        <select v-model="toEpoch">
          <option v-for="e in store.epochs" :key="e" :value="e">{{ e }}</option>
        </select>
      </div>
      <button class="btn" @click="loadTransfer">分析</button>
    </div>

    <div class="grid">
      <div class="card">
        <h4 class="card-title">土地利用转移矩阵（桑基图）</h4>
        <EmptyState v-if="transferEmpty" :hint="transferNote" />
        <ChartPanel v-else :option="transferOption" height="380px" />
      </div>

      <div class="card">
        <h4 class="card-title">动态度 K 值</h4>
        <div class="filter-row">
          <label>区县</label>
          <select v-model="dynamicDistrict" @change="loadDynamic">
            <option value="">重庆市全域</option>
            <option v-for="d in store.districts" :key="d.code" :value="d.code">{{ d.name }}</option>
          </select>
        </div>
        <EmptyState v-if="dynamicEmpty" :hint="dynamicNote" />
        <ChartPanel v-else :option="dynamicOption" height="360px" />
      </div>

      <div class="card">
        <h4 class="card-title">景观指数</h4>
        <div class="filter-row">
          <label>时相</label>
          <select v-model="landscapeEpoch" @change="loadLandscape">
            <option v-for="e in store.epochs" :key="e" :value="e">{{ e }}</option>
          </select>
          <label>指数</label>
          <select v-model="landscapeMetric" @change="loadLandscape">
            <option value="pd">PD 斑块密度</option>
            <option value="lsi">LSI 形状指数</option>
            <option value="contag">CONTAG 蔓延度</option>
            <option value="shdi">SHDI 香农多样性</option>
          </select>
        </div>
        <EmptyState v-if="landscapeEmpty" :hint="landscapeNote" />
        <ChartPanel v-else :option="landscapeOption" height="340px" />
      </div>

      <div class="card">
        <h4 class="card-title">变化热点（GeoJSON）</h4>
        <div class="filter-row">
          <label>时相</label>
          <select v-model="hotspotEpoch" @change="loadHotspot">
            <option v-for="e in store.epochs" :key="e" :value="e">{{ e }}</option>
          </select>
          <label>地类</label>
          <select v-model="hotspotClass" @change="loadHotspot">
            <option value="">全部</option>
            <option v-for="c in store.legendClasses" :key="c.code" :value="c.code">{{ c.name }}</option>
          </select>
        </div>
        <div class="hot-map-wrap">
          <MapPanel ref="hotMap" :show-landuse="false" />
          <div v-if="hotspotEmpty" class="hot-empty">
            <EmptyState />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch, nextTick } from 'vue'
import MapPanel from '../components/MapPanel.vue'
import ChartPanel from '../components/ChartPanel.vue'
import EmptyState from '../components/EmptyState.vue'
import { api, isEmptyData, errorNote } from '../api/index.js'
import { createGeoJsonLayer } from '../map/map.js'
import { useLanduseStore } from '../stores/landuse.js'
import { CHART_PALETTE, CHART_AXIS_COLOR, CHART_SPLIT_COLOR } from '../theme.js'

const store = useLanduseStore()
const hotMap = ref(null)

const fromEpoch = ref(null)
const toEpoch = ref(null)

const transfer = ref([])
const transferNote = ref('')
const transferEmpty = computed(() => isEmptyData(transfer.value))

const dynamic = ref([])
const dynamicDistrict = ref('')
const dynamicNote = ref('')
const dynamicEmpty = computed(() => isEmptyData(dynamic.value))

const landscape = ref([])
const landscapeEpoch = ref(null)
const landscapeMetric = ref('pd')
const landscapeNote = ref('')
const landscapeEmpty = computed(() => isEmptyData(landscape.value))

const hotspot = ref(null)
const hotspotEpoch = ref(null)
const hotspotClass = ref('')
const hotspotEmpty = computed(() => {
  if (!hotspot.value) return true
  const fc = hotspot.value
  return !(fc && fc.type === 'FeatureCollection' && Array.isArray(fc.features) && fc.features.length > 0)
})

// 初始化默认时相（等 store 元数据加载完成后设置）
watch(
  () => store.epochs,
  (epochs) => {
    if (!epochs.length) return
    fromEpoch.value = fromEpoch.value ?? epochs[0]
    toEpoch.value = toEpoch.value ?? epochs[epochs.length - 1]
    landscapeEpoch.value = landscapeEpoch.value ?? epochs[epochs.length - 1]
    hotspotEpoch.value = hotspotEpoch.value ?? epochs[epochs.length - 1]
  },
  { immediate: true }
)

// ---- 转移矩阵：桑基图 ----
const transferOption = computed(() => {
  if (!transfer.value.length) return {}
  const nameOf = (code) => store.classNameMap[code] || String(code)
  const codes = []
  transfer.value.forEach((t) => {
    if (!codes.includes(t.from_class)) codes.push(t.from_class)
    if (!codes.includes(t.to_class)) codes.push(t.to_class)
  })
  const nodes = codes.map((code) => ({ name: nameOf(code) }))
  const links = transfer.value.map((t) => ({
    source: nameOf(t.from_class),
    target: nameOf(t.to_class),
    value: Number(t.area_km2) || 0
  }))
  return {
    color: CHART_PALETTE,
    tooltip: { trigger: 'item', triggerOn: 'mousemove' },
    series: [
      {
        type: 'sankey',
        layout: 'none',
        emphasis: { focus: 'adjacency' },
        data: nodes,
        links,
        // 实色描边（禁渐变）
        lineStyle: { color: '#2166ac', opacity: 0.35, curveness: 0.5 },
        itemStyle: { color: '#2166ac' },
        label: { color: '#1f2937' }
      }
    ]
  }
})

// ---- 动态度 K 值：按地类分组的柱状图 ----
const dynamicOption = computed(() => {
  if (!dynamic.value.length) return {}
  const nameOf = (code) => store.classNameMap[code] || String(code)
  const periods = []
  dynamic.value.forEach((d) => {
    const p = `${d.from_epoch}→${d.to_epoch}`
    if (!periods.includes(p)) periods.push(p)
  })
  const classCodes = []
  dynamic.value.forEach((d) => {
    if (!classCodes.includes(d.class)) classCodes.push(d.class)
  })
  const series = classCodes.map((code) => ({
    name: nameOf(code),
    type: 'bar',
    data: periods.map((p) => {
      const [f, t] = p.split('→')
      const row = dynamic.value.find(
        (d) => String(d.from_epoch) === f && String(d.to_epoch) === t && String(d.class) === String(code)
      )
      return row ? Number(row.k_value) : null
    })
  }))
  return {
    color: CHART_PALETTE,
    tooltip: { trigger: 'axis' },
    legend: { type: 'scroll', top: 0 },
    grid: { left: 50, right: 20, top: 40, bottom: 30 },
    xAxis: { type: 'category', data: periods, axisLine: { lineStyle: { color: CHART_AXIS_COLOR } } },
    yAxis: {
      type: 'value',
      name: 'K 值',
      splitLine: { lineStyle: { color: CHART_SPLIT_COLOR } }
    },
    series
  }
})

// ---- 景观指数：柱状图 ----
const landscapeOption = computed(() => {
  if (!landscape.value.length) return {}
  const nameOf = (code) => store.classNameMap[code] || String(code)
  const cats = landscape.value.map((r) => nameOf(r.class) || String(r.class))
  const values = landscape.value.map((r) => Number(r.value) || 0)
  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 50, right: 20, top: 20, bottom: 30 },
    xAxis: {
      type: 'category',
      data: cats,
      axisLabel: { rotate: 30 },
      axisLine: { lineStyle: { color: CHART_AXIS_COLOR } }
    },
    yAxis: { type: 'value', splitLine: { lineStyle: { color: CHART_SPLIT_COLOR } } },
    series: [{ type: 'bar', data: values, itemStyle: { color: '#2166ac' } }]
  }
})

async function loadTransfer() {
  try {
    const data = await api.getLanduseTransfer({ from_epoch: fromEpoch.value, to_epoch: toEpoch.value })
    if (Array.isArray(data)) {
      transfer.value = data
      transferNote.value = ''
    } else {
      transfer.value = []
      transferNote.value = (data && data.note) || ''
    }
  } catch (e) {
    console.error('加载转移矩阵失败：', e)
    transfer.value = []
    transferNote.value = errorNote(e)
  }
}

async function loadDynamic() {
  try {
    const params = {}
    if (dynamicDistrict.value) params.district = dynamicDistrict.value
    const data = await api.getLanduseDynamic(params)
    if (Array.isArray(data)) {
      dynamic.value = data
      dynamicNote.value = ''
    } else {
      dynamic.value = []
      dynamicNote.value = (data && data.note) || ''
    }
  } catch (e) {
    console.error('加载动态度失败：', e)
    dynamic.value = []
    dynamicNote.value = errorNote(e)
  }
}

async function loadLandscape() {
  try {
    const data = await api.getLanduseLandscape({
      epoch: landscapeEpoch.value,
      district: dynamicDistrict.value || undefined,
      metric: landscapeMetric.value
    })
    if (Array.isArray(data)) {
      landscape.value = data
      landscapeNote.value = ''
    } else {
      landscape.value = []
      landscapeNote.value = (data && data.note) || ''
    }
  } catch (e) {
    console.error('加载景观指数失败：', e)
    landscape.value = []
    landscapeNote.value = errorNote(e)
  }
}

let hotspotLayer = null
async function loadHotspot() {
  try {
    const params = { epoch: hotspotEpoch.value }
    if (hotspotClass.value) params.class = hotspotClass.value
    const data = await api.getLanduseHotspot(params)
    hotspot.value = data
    renderHotspot()
  } catch (e) {
    console.error('加载热点失败：', e)
    hotspot.value = null
    clearHotspotLayer()
  }
}

function clearHotspotLayer() {
  const map = hotMap.value?.getMap()
  if (map && hotspotLayer) {
    map.removeLayer(hotspotLayer)
    hotspotLayer = null
  }
}

async function renderHotspot() {
  clearHotspotLayer()
  if (!hotspot.value || hotspotEmpty.value) return
  await nextTick()
  const map = hotMap.value?.getMap()
  if (!map) return
  hotspotLayer = createGeoJsonLayer(hotspot.value)
  map.addLayer(hotspotLayer)
}

onMounted(() => {
  loadTransfer()
  loadDynamic()
  loadLandscape()
  loadHotspot()
})
</script>

<style scoped>
.change-view {
  display: flex;
  flex-direction: column;
  gap: 12px;
  min-height: 0;
}

.toolbar {
  display: flex;
  align-items: flex-end;
  gap: 16px;
  flex-wrap: wrap;
}

.toolbar-item {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: 12px;
  color: var(--color-muted);
}

.toolbar-item select,
.filter-row select {
  padding: 6px 8px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  min-width: 100px;
}

.btn {
  padding: 7px 18px;
  border: 1px solid var(--color-primary);
  border-radius: var(--radius-sm);
  background: var(--color-primary);
  color: #ffffff;
}

.btn:hover {
  background: var(--color-primary-dark);
  border-color: var(--color-primary-dark);
}

.grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  flex: 1;
  min-height: 0;
}

.card {
  background: var(--color-panel);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  padding: 14px;
  min-height: 200px;
  box-shadow: var(--shadow-sm);
}

.card-title {
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 10px;
  color: var(--color-deep);
}

.filter-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 10px;
  font-size: 12px;
  color: var(--color-muted);
  flex-wrap: wrap;
}

.hot-map-wrap {
  position: relative;
  height: 340px;
  border-radius: var(--radius-sm);
  overflow: hidden;
  border: 1px solid var(--color-border);
}

.hot-empty {
  position: absolute;
  inset: 0;
  background: var(--color-panel);
}
</style>
