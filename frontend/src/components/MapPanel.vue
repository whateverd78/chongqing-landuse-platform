<template>
  <div class="map-panel">
    <div ref="mapEl" class="map-el"></div>
    <slot name="overlay"></slot>
  </div>
</template>

<script setup>
import { ref, onMounted, onBeforeUnmount, watch } from 'vue'
import {
  createMap,
  createLanduseLayer,
  updateLanduseLayer,
  createLanduseOverviewLayer,
  updateLanduseOverviewLayer,
  createBoundaryLayer,
  USE_GEOSERVER
} from '../map/map.js'
import { api } from '../api/index.js'

const props = defineProps({
  // 当前要展示的土地利用时相
  epoch: { type: [Number, String], default: null },
  // 由 /api/layers 选中的图层项（优先于 epoch 的旧概览）
  layer: { type: Object, default: null },
  // 是否叠加土地利用图层
  showLanduse: { type: Boolean, default: true },
  // 是否叠加行政边界（38 区县）
  showBoundary: { type: Boolean, default: true },
  // 概览就位后是否自动缩放到影像范围
  fitOnLoad: { type: Boolean, default: true },
  // 当前勾选的 PLUS 2030 情景变化图层（非正式/演示口径）
  scenarios: { type: Array, default: () => [] }
})

// 后端 /api/overviews/boundary 提供显示用对齐边界（EPSG:4326）：
// 市级外轮廓（与数据掩膜一致）+ 38 区县内部界线（DataV GCJ-02 已还原，裁剪至市级边界）
const BOUNDARY_URL = '/api/overviews/boundary'

const mapEl = ref(null)
let map = null
let landuseLayer = null
let boundaryLayer = null
let scenarioLayers = {}
let hasFit = false
let lastLayerId = null

const overviews = ref([])

function ensureMap() {
  if (!map && mapEl.value) {
    map = createMap(mapEl.value)
  }
  return map
}

function overviewFor(epoch) {
  const e = Number(epoch)
  return overviews.value.find((o) => Number(o.year) === e) || null
}

function syncLanduse() {
  if (!map) return
  const item = props.layer || overviewFor(props.epoch)
  if (props.showLanduse && item) {
    if (!landuseLayer) {
      landuseLayer = USE_GEOSERVER
        ? createLanduseLayer(props.epoch)
        : createLanduseOverviewLayer(item)
      map.addLayer(landuseLayer)
    } else if (USE_GEOSERVER) {
      updateLanduseLayer(landuseLayer, props.epoch)
    } else {
      updateLanduseOverviewLayer(landuseLayer, item)
    }
    // 图层首次加载或切换图层/年份时，自动缩放到图层范围
    const itemId = item.id || String(item.year || '')
    if (props.fitOnLoad && itemId !== lastLayerId && Array.isArray(item.extent3857) && item.extent3857.length === 4) {
      map.getView().fit(item.extent3857, { padding: [24, 24, 24, 24], maxZoom: 12 })
      lastLayerId = itemId
      hasFit = true
    }
  } else if (landuseLayer) {
    map.removeLayer(landuseLayer)
    landuseLayer = null
  }
}

async function loadOverviews() {
  try {
    const data = await api.getOverviews()
    overviews.value = Array.isArray(data && data.items) ? data.items : []
  } catch (e) {
    console.error('加载概览清单失败：', e)
    overviews.value = []
  }
  syncLanduse()
}

function syncScenarioLayers() {
  if (!map) return
  const active = new Map((props.scenarios || []).map((s) => [s.code, s]))
  // 移除已取消勾选的情景
  for (const [code, layer] of Object.entries(scenarioLayers)) {
    if (!active.has(code)) {
      map.removeLayer(layer)
      delete scenarioLayers[code]
    }
  }
  // 新增已勾选的情景（ImageStatic 变化叠加层，位于当前土地利用层之上）
  for (const [code, item] of active.entries()) {
    if (scenarioLayers[code]) continue
    const layer = createLanduseOverviewLayer({ ...item, id: `scenario-${code}` })
    map.addLayer(layer)
    scenarioLayers[code] = layer
  }
}

function syncBoundary() {
  if (!map) return
  if (props.showBoundary) {
    if (!boundaryLayer) {
      createBoundaryLayer(`${BOUNDARY_URL}?v=${Date.now()}`).then((layer) => {
        if (!layer) return
        boundaryLayer = layer
        if (props.showBoundary && map) map.addLayer(layer)
      })
    }
  } else if (boundaryLayer) {
    map.removeLayer(boundaryLayer)
    boundaryLayer = null
  }
}

onMounted(() => {
  ensureMap()
  loadOverviews()
  syncBoundary()
  syncScenarioLayers()
})

onBeforeUnmount(() => {
  if (map) {
    map.setTarget(undefined)
  }
  map = null
  landuseLayer = null
  boundaryLayer = null
  scenarioLayers = {}
})

watch(
  () => [props.epoch, props.showLanduse, props.layer && (props.layer.id || props.layer.year)],
  () => syncLanduse()
)
watch(overviews, () => syncLanduse())
watch(
  () => props.showBoundary,
  () => syncBoundary()
)
watch(
  () => props.scenarios,
  () => syncScenarioLayers(),
  { deep: true }
)

// 暴露地图实例，供视图叠加 GeoJSON（热点）等图层
defineExpose({
  getMap: () => map
})
</script>

<style scoped>
.map-panel {
  position: relative;
  width: 100%;
  height: 100%;
  min-height: 200px;
}

.map-el {
  position: absolute;
  inset: 0;
}
</style>
