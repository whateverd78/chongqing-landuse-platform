<template>
  <div class="district-view">
    <aside class="panel left-panel">
      <div class="card">
        <h4 class="card-title">区县专题地图</h4>
        <label class="field-label">选择区县</label>
        <select v-model="selectedCode" class="district-select">
          <option v-for="p in profiles" :key="p.code" :value="p.code">{{ p.name }}</option>
        </select>
        <div class="hint">38 个区县逐县展示；地图自动定位并高亮所选区县。</div>
      </div>
      <div class="card">
        <h4 class="card-title">年份</h4>
        <div class="year-grid">
          <button v-for="y in years" :key="y" type="button" class="year-btn" :class="{ active: year === y }" @click="year = y">{{ y }}</button>
        </div>
        <div class="hint">六类土地面积为 CLCD 参考口径（非 T3 正式分类）。</div>
      </div>
      <div v-if="selectedProfile" class="card">
        <h4 class="card-title">区县概况</h4>
        <div class="kv-line"><span>行政区面积</span><b>{{ fmt(selectedProfile.area_km2) }} km²</b></div>
        <div class="kv-line"><span>{{ year }} 分类有效面积</span><b>{{ fmt(selectedProfile.valid_area_km2[year]) }} km²</b></div>
        <div class="kv-line"><span>POI 总数（2026 快照）</span><b>{{ selectedProfile.poi.total }} 个</b></div>
        <div class="kv-line"><span>常住人口（WorldPop 2025 估算）</span><b>{{ fmt(selectedProfile.population.value) }} 人</b></div>
        <div class="kv-line"><span>GDP 2020（实测）</span><b>{{ fmt(selectedProfile.gdp['2020'].value) }} 亿元</b></div>
        <div class="kv-line"><span>GDP 2025 SSP2 投影</span><b>{{ fmt(selectedProfile.gdp['2025_ssp2'].value) }} 亿元</b></div>
      </div>
    </aside>

    <section class="map-area">
      <MapPanel
        ref="mapPanel"
        :epoch="year"
        :layer="currentLayer"
        :show-boundary="true"
        :fit-on-load="false"
      />
      <div class="map-caption">区县专题地图 · {{ selectedProfile ? selectedProfile.name : '—' }} · {{ year }}</div>
    </section>

    <aside class="panel right-panel">
      <div class="card">
        <h4 class="card-title">{{ selectedProfile ? selectedProfile.name : '区县信息' }}</h4>
        <div class="source-note">数据：CLCD {{ year }} 参考分类、WorldPop 2025、RESDC 2020 GDP、SSP2 2025 投影、OSM 2026-12-24 POI。</div>
        <div v-if="!selectedProfile" class="muted">请选择区县。</div>
        <template v-else>
          <div class="row-title">六类土地面积（{{ year }}）</div>
          <ul class="class-list">
            <li v-for="c in classRows" :key="c.class" class="class-row">
              <span class="dot" :style="{ background: colorOf(c.class) }"></span>
              <span class="cname">{{ c.name }}</span>
              <span class="carea">{{ fmt(c.area_km2) }} km²</span>
              <span class="cratio">{{ (c.ratio * 100).toFixed(2) }}%</span>
            </li>
          </ul>
          <div class="row-title">POI（OSM 2026-12-24，共 {{ selectedProfile.poi.total }} 个）</div>
          <ul class="poi-list">
            <li v-for="p in selectedProfile.poi.top_categories.slice(0, 8)" :key="p.fclass">
              <span>{{ p.fclass }}</span><b>{{ p.count }}</b>
            </li>
          </ul>
          <div class="row-title">人口与 GDP</div>
          <div class="note-line">人口：WorldPop 2025 100m 格网数求和，<b>估算、非普查</b>。</div>
          <div class="note-line">GDP 2020：RESDC 1km 实测，单位亿元（2020 年价）。</div>
          <div class="note-line">GDP 2025：ScienceDB SSP2 <b>情景投影，非实测</b>，仅参考。</div>
          <div class="note-line">六类面积为 CLCD 参考口径，不是 T3 低精度非正式分类；本页为区县专题展示。</div>
        </template>
      </div>
    </aside>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, ref, watch } from 'vue'
import MapPanel from '../components/MapPanel.vue'
import { api } from '../api/index.js'
import { createGeoJsonLayer } from '../map/map.js'
import { useLanduseStore } from '../stores/landuse.js'

const store = useLanduseStore()
const mapPanel = ref(null)
const profiles = ref([])
const selectedCode = ref(null)
const year = ref(2025)
const layerItems = ref([])
const years = [2000, 2005, 2010, 2015, 2020, 2025]
const districtsGeo = ref(null)
const highlightLayer = ref(null)
let map = null

const selectedProfile = computed(() => profiles.value.find((p) => p.code === selectedCode.value) || null)
const currentLayer = computed(() => layerItems.value.find((it) => it.group === 'clcd' && Number(it.year) === Number(year.value)) || null)
const classRows = computed(() => selectedProfile.value?.class_areas?.[String(year.value)] || [])
const colorOf = (code) => store.classColorMap[code] || '#BDBDBD'
const fmt = (v) => (v == null ? '—' : Number(v).toLocaleString('zh-CN', { maximumFractionDigits: 1 }))

function ensureMap() {
  if (!map && mapPanel.value?.getMap) map = mapPanel.value.getMap()
  return map
}

async function focusDistrict() {
  await nextTick()
  const m = ensureMap()
  if (!m) {
    setTimeout(focusDistrict, 180)
    return
  }
  if (highlightLayer.value) {
    m.removeLayer(highlightLayer.value)
    highlightLayer.value = null
  }
  const p = selectedProfile.value
  if (!p || !districtsGeo.value) return
  const feature = districtsGeo.value.features.find((f) => Number(f.properties?.adcode ?? f.properties?.code) === Number(p.code))
  if (feature) {
    const layer = createGeoJsonLayer({ type: 'FeatureCollection', features: [feature] })
    m.addLayer(layer)
    highlightLayer.value = layer
  }
  if (Array.isArray(p.extent3857) && p.extent3857.length === 4) {
    m.getView().fit(p.extent3857, { padding: [36, 36, 36, 36], maxZoom: 12 })
  }
}

onMounted(async () => {
  try {
    const data = await api.getDistrictProfiles()
    profiles.value = Array.isArray(data?.items) ? data.items : []
    if (profiles.value.length) selectedCode.value = profiles.value[0].code
  } catch (e) {
    console.error('加载区县档案失败：', e)
    profiles.value = []
  }
  try {
    const data = await api.getLayers()
    layerItems.value = Array.isArray(data?.items) ? data.items : []
  } catch (e) {
    console.error('加载CLCD底图图层失败：', e)
    layerItems.value = []
  }
  try {
    const res = await fetch('/static/districts/districts.geojson', { cache: 'no-store' })
    if (res.ok) districtsGeo.value = await res.json()
  } catch (e) {
    console.error('加载区县边界失败：', e)
  }
  await focusDistrict()
})

watch([selectedCode, () => year.value], () => { focusDistrict() })
</script>

<style scoped>
.district-view { display: flex; height: 100%; gap: 12px; min-height: 0; }
.panel { display: flex; flex-direction: column; gap: 12px; overflow: auto; }
.left-panel { width: 250px; flex: 0 0 250px; }
.right-panel { width: 330px; flex: 0 0 330px; }
.map-area { flex: 1; min-width: 0; position: relative; border-radius: var(--radius-md); overflow: hidden; border: 1px solid var(--color-border); background: #e8edf3; }
.map-caption { position: absolute; left: 14px; bottom: 14px; background: rgba(255,255,255,.9); padding: 6px 10px; border-radius: 6px; font-size: 12px; color: #334155; border: 1px solid var(--color-border); }
.card { background: var(--color-panel); border: 1px solid var(--color-border); border-radius: var(--radius-md); padding: 14px; box-shadow: var(--shadow-sm); }
.card-title { font-size: 14px; font-weight: 600; margin-bottom: 10px; color: var(--color-deep); }
.field-label { display: block; font-size: 12px; color: #64748b; margin-bottom: 5px; }
.district-select { width: 100%; padding: 7px 8px; border: 1px solid var(--color-border); border-radius: 6px; background: #fff; font-size: 13px; }
.hint { font-size: 11px; color: #64748b; line-height: 1.55; margin-top: 8px; }
.year-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 6px; }
.year-btn { border: 1px solid var(--color-border); background: #fff; border-radius: 5px; padding: 6px 4px; cursor: pointer; font-size: 12px; }
.year-btn.active { background: #2166ac; color: #fff; border-color: #2166ac; }
.kv-line { display: flex; justify-content: space-between; gap: 10px; font-size: 12px; padding: 4px 0; border-bottom: 1px dashed #e2e8f0; }
.kv-line span { color: #64748b; }
.kv-line b { font-weight: 600; color: #1e293b; text-align: right; }
.source-note { font-size: 11px; color: #64748b; line-height: 1.55; margin-bottom: 10px; }
.row-title { font-size: 13px; font-weight: 600; margin: 13px 0 7px; color: #1e293b; }
.class-list, .poi-list { list-style: none; padding: 0; margin: 0; }
.class-row { display: grid; grid-template-columns: 12px 1fr auto auto; gap: 7px; align-items: center; font-size: 12px; padding: 4px 0; }
.dot { width: 10px; height: 10px; border-radius: 2px; display: inline-block; }
.carea { color: #334155; text-align: right; }
.cratio { width: 48px; color: #64748b; text-align: right; }
.poi-list li { display: flex; justify-content: space-between; gap: 10px; font-size: 12px; padding: 3px 0; border-bottom: 1px dashed #e2e8f0; }
.note-line { font-size: 12px; color: #475569; line-height: 1.65; margin: 5px 0; }
.muted { color: #64748b; font-size: 12px; }
</style>
