<template>
  <div class="one-map">
    <aside class="panel left-panel">
      <div class="card">
        <LayerSwitcher
          :groups="layerGroups"
          :active-group="activeGroup"
          :years="layerYears"
          :active-year="store.currentEpoch"
          :variants="layerVariants"
          :active-variant="activeVariant"
          :active-scenarios="activeScenarios"
          :show-boundary="boundaryVisible"
          :show-overlays="!isTerrain3D"
          @select-group="selectGroup"
          @select-year="selectYear"
          @select-variant="selectVariant"
          @toggle-boundary="onToggleBoundary"
          @toggle-scenario="onToggleScenario"
        />
      </div>
      <div class="card">
        <h4 class="card-title">图例</h4>
        <p class="nonformal-banner">非正式/演示版：分类精度未达到任务书目标（OA/Kappa 均未达标）；2030 情景仅为参考，不作正式规划依据。</p>
        <ul class="legend">
          <li v-for="c in legendItems" :key="c.code || c.name" class="legend-item">
            <span class="swatch" :style="{ background: c.color }"></span>
            <span class="legend-name">{{ c.name }}</span>
          </li>
        </ul>
        <p v-if="currentLayer && currentLayer.note" class="layer-note">{{ currentLayer.note }}</p>
        <p v-if="currentLayer && currentLayer.source" class="layer-note">数据源：{{ currentLayer.source }}</p>
        <p v-if="currentLayer && currentLayer.record_url" class="layer-note">
          <a :href="currentLayer.record_url" target="_blank" rel="noopener" class="record-link">查看数据记录页 ↗</a>
        </p>
      </div>
    </aside>

    <section class="map-area">
      <Terrain3DViewer
        v-if="isTerrain3D"
        :year="Number(mapLayer.year) || 2025"
        :label="mapLayer.label"
        @legend-change="onTerrainLegend"
      />
      <MapPanel
        v-else
        ref="mapPanel"
        :epoch="store.currentEpoch"
        :layer="mapLayer"
        :show-boundary="boundaryVisible"
        :scenarios="activeScenarioLayers"
      />
    </section>

    <aside class="panel right-panel">
      <div class="card">
        <h4 class="card-title">{{ rightTitle }}</h4>

        <!-- CLCD：沿用后端统计接口（支持区县筛选） -->
        <template v-if="isClcd">
          <div class="filter-row">
            <label>区县</label>
            <select v-model="district" @change="loadStat">
              <option value="">重庆市全域</option>
              <option v-for="d in store.districts" :key="d.code" :value="d.code">
                {{ d.name }}
              </option>
            </select>
          </div>
          <div v-if="loading" class="muted">加载中…</div>
          <EmptyState v-else-if="statEmpty" :hint="statNote" />
          <ul v-else class="stat-list">
            <li v-for="item in stat" :key="item.class" class="stat-item">
              <span class="swatch" :style="{ background: colorOf(item.class) }"></span>
              <span class="stat-name">{{ item.name || nameOf(item.class) }}</span>
              <span class="stat-area">{{ fmtArea(item.area_km2) }}</span>
              <span class="stat-ratio">{{ fmtRatio(item.ratio) }}</span>
            </li>
          </ul>
          <p v-if="currentLayer && currentLayer.note" class="muted stat-source">{{ currentLayer.note }}</p>
          <p v-if="statSource" class="muted stat-source">来源：{{ statSource }}</p>
        </template>

        <!-- 其他图层：读取图层目录附带的真实统计/说明 -->
        <template v-else>
          <div v-if="!currentLayer" class="muted">请选择数据图层</div>
          <template v-else>
            <template v-if="currentLayer.stats && currentLayer.stats.type === 'landcover'">
              <ul class="stat-list">
                <li v-for="item in currentLayer.stats.classes" :key="item.class" class="stat-item">
                  <span class="swatch" :style="{ background: colorOf(item.class) }"></span>
                  <span class="stat-name">{{ item.name || nameOf(item.class) }}</span>
                  <span class="stat-area">{{ fmtArea(item.area_km2) }}</span>
                  <span class="stat-ratio">{{ fmtRatio(item.ratio) }}</span>
                </li>
              </ul>
              <p v-if="currentLayer.stats.source" class="muted stat-source">来源：{{ currentLayer.stats.source }}</p>
              <p v-if="currentLayer.stats.note" class="muted stat-source">{{ currentLayer.stats.note }}</p>
            </template>
            <template v-else-if="currentLayer.stats && currentLayer.stats.rows">
              <ul class="kv-list">
                <li v-for="row in currentLayer.stats.rows" :key="row.label" class="kv-item">
                  <span class="kv-label">{{ row.label }}</span>
                  <span class="kv-value">{{ fmtValue(row.value) }}<span v-if="row.unit" class="kv-unit"> {{ row.unit }}</span></span>
                </li>
              </ul>
              <p v-if="currentLayer.stats.note" class="muted stat-source">{{ currentLayer.stats.note }}</p>
            </template>
            <p v-if="currentLayer.note" class="muted stat-source">{{ currentLayer.note }}</p>
            <p v-if="currentLayer.source" class="muted stat-source">数据源：{{ currentLayer.source }}</p>
          </template>
        </template>
        <p v-if="currentLayer && currentLayer.record_url" class="muted stat-source">
          <a :href="currentLayer.record_url" target="_blank" rel="noopener" class="record-link">查看数据记录页 ↗</a>
        </p>
        <p class="muted stat-source">
          <a href="/static/docs/data-sources.html" target="_blank" rel="noopener" class="record-link">数据来源与使用声明 ↗</a>
        </p>
      </div>
      <div v-if="activeScenarioLayers.length" class="card">
        <h4 class="card-title">情景图层（非正式）</h4>
        <p class="nonformal-banner">变化像元按 2030 新地类着色；未变化透明。草地/未利用地样本极少，面积与精度谨慎解读。</p>
        <ul class="legend">
          <li v-for="item in activeScenarioLayers" :key="item.code" class="legend-item">
            <span class="swatch" :style="{ background: scenarioSwatch(item.code) }"></span>
            <span class="legend-name">{{ item.name }}（相对 2025 变化）</span>
          </li>
          <li v-for="c in scenarioLegendClasses" :key="'c' + c.code" class="legend-item">
            <span class="swatch" :style="{ background: c.color }"></span>
            <span class="legend-name">{{ c.name }}</span>
          </li>
        </ul>
      </div>
    </aside>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import MapPanel from '../components/MapPanel.vue'
import Terrain3DViewer from '../components/Terrain3DViewer.vue'
import LayerSwitcher from '../components/LayerSwitcher.vue'
import EmptyState from '../components/EmptyState.vue'
import { api, isEmptyData, errorNote } from '../api/index.js'
import { useLanduseStore } from '../stores/landuse.js'

const store = useLanduseStore()
const mapPanel = ref(null)

const district = ref('')
const stat = ref([])
const statNote = ref('')
const statSource = ref('')
const loading = ref(false)

const boundaryVisible = ref(true)

// T5b/T6：PLUS 2030 情景变化图层（非正式/演示口径）
const scenarioLayerItems = ref([])
const activeScenarios = ref([])
const activeScenarioLayers = computed(() => scenarioLayerItems.value.filter((s) => activeScenarios.value.includes(s.code)))
const scenarioLegendClasses = computed(() => {
  const seen = new Set()
  const out = []
  activeScenarioLayers.value.forEach((s) => (s.legend || []).forEach((c) => {
    if (!seen.has(c.code)) { seen.add(c.code); out.push(c) }
  }))
  return out
})
const scenarioColor = {
  natural: '#2a74c6',
  farmland: '#f3c43f',
  ecological: '#228b54'
}
function scenarioSwatch(code) { return scenarioColor[code] || '#8a94a6' }
function onToggleScenario(s, checked) {
  const key = s.code || s.id
  if (checked) {
    if (!activeScenarios.value.includes(key)) activeScenarios.value = [...activeScenarios.value, key]
  } else {
    activeScenarios.value = activeScenarios.value.filter((x) => x !== key)
  }
}
async function loadScenarioLayers() {
  try {
    const data = await api.getSimulationLayers()
    scenarioLayerItems.value = Array.isArray(data && data.items) ? data.items : []
  } catch (e) {
    console.error('加载情景图层失败：', e)
    scenarioLayerItems.value = []
  }
}

// 全部清洗数据的可视化图层目录（/api/layers）
const layerGroups = ref([])
const layerItems = ref([])
const activeGroup = ref('terrain3d')
const statCache = new Map()

const activeVariant = ref('')

const layerYears = computed(() => {
  const g = layerGroups.value.find((x) => x.id === activeGroup.value)
  return g ? [...g.years].sort((a, b) => Number(a) - Number(b)) : []
})

const layerVariants = computed(() => {
  const g = layerGroups.value.find((x) => x.id === activeGroup.value)
  return g && Array.isArray(g.variants) ? g.variants : []
})

const currentLayer = computed(() => {
  const g = layerGroups.value.find((x) => x.id === activeGroup.value)
  const variant = g && Array.isArray(g.variants) && g.variants.length
    ? (activeVariant.value || g.variants[0].id)
    : ''
  return layerItems.value.find(
    (it) => it.group === activeGroup.value
      && Number(it.year) === Number(store.currentEpoch)
      && (!variant || it.variant === variant)
  ) || null
})

// 地图图层做 120ms 防抖：快速连续切换时只加载最后停下来的图层，
// 避免中间图层反复解码/重建 ImageStatic 造成卡顿；左右说明仍即时联动。
const mapLayer = ref(null)
const terrainLegend = ref(null)
let mapTimer = null
watch(
  currentLayer,
  (layer) => {
    terrainLegend.value = null
    if (mapTimer) clearTimeout(mapTimer)
    mapTimer = setTimeout(() => {
      mapLayer.value = layer
      mapTimer = null
    }, 120)
  },
  { immediate: true }
)

onBeforeUnmount(() => {
  if (mapTimer) clearTimeout(mapTimer)
})

const legendItems = computed(() => {
  if (terrainLegend.value) return terrainLegend.value
  if (currentLayer.value && Array.isArray(currentLayer.value.legend) && currentLayer.value.legend.length) {
    return currentLayer.value.legend
  }
  return store.legendClasses
})

function onTerrainLegend(items) {
  terrainLegend.value = Array.isArray(items) && items.length ? items : null
}

const isClcd = computed(() => activeGroup.value === 'clcd')

const isTerrain3D = computed(() => Boolean(mapLayer.value && mapLayer.value.viewer === '3d'))

const rightTitle = computed(() => {
  if (!currentLayer.value) return '数据说明'
  if (isClcd.value) return `CLCD ${store.currentEpoch} 地类面积`
  const g = layerGroups.value.find((x) => x.id === activeGroup.value)
  if (g && activeGroup.value === 'terrain3d') return `${g.label} · ${store.currentEpoch} 年`
  return g ? `${g.label} · 数据说明` : '数据说明'
})

function selectGroup(id) {
  activeGroup.value = id
  const g = layerGroups.value.find((x) => x.id === id)
  const years = g ? [...g.years].sort((a, b) => Number(a) - Number(b)) : []
  if (years.length && !years.map(Number).includes(Number(store.currentEpoch))) {
    store.setCurrentEpoch(years[years.length - 1])
  }
  activeVariant.value = g && Array.isArray(g.variants) && g.variants.length ? g.variants[0].id : ''
}

function selectYear(year) {
  store.setCurrentEpoch(Number(year))
}

function selectVariant(id) {
  activeVariant.value = id
}

async function loadLayers() {
  try {
    const data = await api.getLayers()
    layerGroups.value = Array.isArray(data && data.groups) ? data.groups : []
    layerItems.value = Array.isArray(data && data.items) ? data.items : []
    if (layerGroups.value.length && !layerGroups.value.some((g) => g.id === activeGroup.value)) {
      activeGroup.value = layerGroups.value[0].id
    }
    const ag = layerGroups.value.find((g) => g.id === activeGroup.value)
    if (ag && Array.isArray(ag.variants) && ag.variants.length && !ag.variants.some((v) => v.id === activeVariant.value)) {
      activeVariant.value = ag.variants[0].id
    }
    // 图层 PNG 预热缓存：切换图层组/年份时直接命中浏览器缓存
    layerItems.value.forEach((it) => {
      const img = new Image()
      img.decoding = 'async'
      img.src = it.url
      if (typeof img.decode === 'function') img.decode().catch(() => {})
    })
  } catch (e) {
    console.error('加载图层目录失败：', e)
    layerGroups.value = []
    layerItems.value = []
  }
}

function onToggleBoundary(visible) {
  boundaryVisible.value = visible
}

const statEmpty = computed(() => isEmptyData(stat.value))

function colorOf(code) {
  return store.classColorMap[code] || '#BDBDBD'
}
function nameOf(code) {
  return store.classNameMap[code] || String(code)
}
function fmtArea(v) {
  return v == null ? '—' : `${Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 2 })} km²`
}
function fmtValue(v) {
  if (v == null) return '—'
  if (typeof v === 'number') {
    // 年份不加千分位；统计值按千分位展示
    if (Number.isInteger(v) && v >= 1900 && v <= 2100) return String(v)
    return v.toLocaleString('zh-CN', { maximumFractionDigits: 3 })
  }
  return String(v)
}
function fmtRatio(v) {
  if (v == null) return '—'
  const n = Number(v)
  // ratio 约定为 0~1 的小数；若后端已给百分数则直接展示
  return n <= 1 ? `${(n * 100).toFixed(2)}%` : `${n.toFixed(2)}%`
}

async function loadStat() {
  if (!isClcd.value) return
  const key = `${store.currentEpoch || ''}|${district.value || ''}`
  const cached = statCache.get(key)
  if (cached) {
    stat.value = cached.stat
    statNote.value = cached.note
    statSource.value = cached.source
    return
  }
  loading.value = true
  try {
    const params = { epoch: store.currentEpoch }
    if (district.value) params.district = district.value
    const data = await api.getLanduseStat(params)
    let nextStat = []
    let nextNote = ''
    let nextSource = ''
    if (Array.isArray(data)) {
      nextStat = data
      // 参考地类回退时后端在每行带 source 字段（真实像元统计），如实展示出处
      nextSource = data.length && data[0].source ? data[0].source : ''
    } else {
      nextNote = (data && data.note) || ''
    }
    stat.value = nextStat
    statNote.value = nextNote
    statSource.value = nextSource
    statCache.set(key, { stat: nextStat, note: nextNote, source: nextSource })
  } catch (e) {
    console.error('加载地类面积统计失败：', e)
    stat.value = []
    statNote.value = errorNote(e)
    statSource.value = ''
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  loadLayers()
  loadStat()
  loadScenarioLayers()
})

// 切回 CLCD 时加载其区县/年份统计；其他图层使用 catalog 里的真实统计/说明
watch(activeGroup, (g) => {
  if (g === 'clcd') loadStat()
})

// 切换时相时同步刷新右侧统计
watch(() => store.currentEpoch, () => loadStat())

// 当前图层不支持所选年份时，自动落到该图层可用的最近年份
watch(
  [() => store.currentEpoch, layerYears],
  () => {
    const ys = layerYears.value
    if (ys.length && !ys.map(Number).includes(Number(store.currentEpoch))) {
      store.setCurrentEpoch(ys[ys.length - 1])
    }
  },
  { immediate: true }
)
</script>

<style scoped>
.one-map {
  display: flex;
  height: 100%;
  gap: 12px;
  min-height: 0;
}

.panel {
  display: flex;
  flex-direction: column;
  gap: 12px;
  overflow: auto;
}

.left-panel {
  width: 240px;
  flex: 0 0 240px;
}

.right-panel {
  width: 300px;
  flex: 0 0 300px;
}

.map-area {
  flex: 1;
  min-width: 0;
  border-radius: var(--radius-md);
  overflow: hidden;
  border: 1px solid var(--color-border);
  background: #e8edf3;
}

.card {
  background: var(--color-panel);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  padding: 14px;
  box-shadow: var(--shadow-sm);
}

.card-title {
  font-size: 14px;
  font-weight: 600;
  margin-bottom: 12px;
  color: var(--color-deep);
}

.nonformal-banner {
  background: #fff4e5;
  border: 1px solid #f0b35b;
  color: #8a4b00;
  border-radius: 6px;
  padding: 7px 8px;
  margin-bottom: 10px;
  font-size: 11px;
  line-height: 1.5;
}

.filter-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--color-muted);
}

.filter-row select {
  flex: 1;
  padding: 6px 8px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
}

.legend,
.stat-list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.legend-item,
.stat-item {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.swatch {
  width: 14px;
  height: 14px;
  border-radius: 3px;
  flex: 0 0 14px;
}

.stat-name {
  flex: 1;
}

.stat-area {
  color: var(--color-muted);
  font-size: 12px;
  white-space: nowrap;
}

.stat-ratio {
  width: 52px;
  text-align: right;
  font-size: 12px;
  color: var(--color-primary);
}

.kv-list {
  list-style: none;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.kv-item {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  padding-bottom: 7px;
  border-bottom: 1px dashed var(--color-border);
  font-size: 13px;
}

.kv-label {
  color: var(--color-muted);
  white-space: nowrap;
}

.kv-value {
  color: var(--color-text);
  font-variant-numeric: tabular-nums;
  text-align: right;
  word-break: break-word;
}

.kv-unit {
  color: var(--color-muted);
  font-size: 12px;
  margin-left: 3px;
}

.muted {
  color: var(--color-muted);
  font-size: 13px;
  padding: 12px 0;
}

.stat-source {
  padding: 8px 0 0;
  font-size: 11px;
  line-height: 1.5;
}

.layer-note {
  margin-top: 8px;
  font-size: 11px;
  line-height: 1.55;
  color: var(--color-muted);
  border-top: 1px dashed var(--color-border);
  padding-top: 8px;
}

.record-link {
  color: var(--color-primary);
  text-decoration: underline;
  text-underline-offset: 2px;
}

.record-link:hover {
  color: var(--color-deep);
}
</style>
