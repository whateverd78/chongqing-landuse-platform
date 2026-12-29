<template>
  <div class="stats-view">
    <div class="card">
      <h4 class="card-title">区县土地利用统计</h4>
      <div class="filter-row">
        <label>区县</label>
        <select v-model="district" @change="loadDistrict">
          <option value="">重庆市全域</option>
          <option v-for="d in store.districts" :key="d.code" :value="d.code">{{ d.name }}</option>
        </select>
        <label>时相</label>
        <select v-model="epoch" @change="loadDistrict">
          <option v-for="e in store.epochs" :key="e" :value="e">{{ e }}</option>
        </select>
      </div>
      <EmptyState v-if="districtEmpty" :hint="districtNote" />
      <ChartPanel v-else :option="districtOption" height="360px" />
    </div>

    <div class="card">
      <h4 class="card-title">参考地类面积统计（六期对比）</h4>
      <EmptyState v-if="statsEmpty" :hint="statsNote" />
      <ChartPanel v-else :option="statsOption" height="360px" />
      <p v-if="statsSourceNote" class="source-note">{{ statsSourceNote }}</p>
    </div>

    <div class="card">
      <h4 class="card-title">地理探测器 · 单因子 q 值</h4>
      <div class="filter-row">
        <label>时相</label>
        <select v-model="geoEpoch" @change="loadGeodetector">
          <option v-for="e in store.epochs" :key="e" :value="e">{{ e }}</option>
        </select>
      </div>
      <EmptyState v-if="geoEmpty" :hint="geoNote" />
      <ChartPanel v-else :option="geoOption" height="320px" />
    </div>

    <div class="card">
      <h4 class="card-title">因子交互作用探测</h4>
      <EmptyState v-if="geoEmpty" :hint="geoNote" />
      <table v-else class="table">
        <thead>
          <tr>
            <th>因子 A</th>
            <th>因子 B</th>
            <th>交互类型</th>
            <th>q 值</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, i) in interactions" :key="i">
            <td>{{ factorName(row.factor_a) || row.factor_a || row.a || '—' }}</td>
            <td>{{ factorName(row.factor_b) || row.factor_b || row.b || '—' }}</td>
            <td>{{ row.interaction || row.type || '—' }}</td>
            <td>{{ row.q_value ?? row.q ?? '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, watch } from 'vue'
import ChartPanel from '../components/ChartPanel.vue'
import EmptyState from '../components/EmptyState.vue'
import { api, isEmptyData, errorNote } from '../api/index.js'
import { useLanduseStore } from '../stores/landuse.js'
import { CHART_PALETTE, CHART_AXIS_COLOR, CHART_SPLIT_COLOR } from '../theme.js'

const store = useLanduseStore()

const district = ref('')
const epoch = ref(null)
const districtStat = ref([])
const districtNote = ref('')
const districtEmpty = computed(() => isEmptyData(districtStat.value))

// ---- 参考地类三期统计（/api/stats，GlobeLand30 真实像元聚合）----
const refStats = ref(null)
const refStatsNote = ref('')
const statsEpochs = computed(() => (refStats.value && Array.isArray(refStats.value.epochs)) ? refStats.value.epochs : [])
const statsEmpty = computed(() => statsEpochs.value.length === 0)
const statsSourceNote = computed(() => {
  if (!refStats.value) return ''
  const srcs = [...new Set(statsEpochs.value.map((e) => e.source).filter(Boolean))]
  return `数据来源：${srcs.join('；')}。${refStats.value.note || ''}`
})

const geoEpoch = ref(null)
const geodetector = ref(null)
const geoNote = ref('')
const geoEmpty = computed(() => isEmptyData(geodetector.value))

watch(
  () => store.epochs,
  (epochs) => {
    if (!epochs.length) return
    epoch.value = epoch.value ?? epochs[epochs.length - 1]
    geoEpoch.value = geoEpoch.value ?? epochs[epochs.length - 1]
  },
  { immediate: true }
)

function factorName(id) {
  const f = store.factors.find((x) => String(x.id) === String(id))
  return f ? f.name : ''
}

// ---- 区县统计：饼图（扇区颜色遵循六期地类图例色）----
const districtOption = computed(() => {
  if (!districtStat.value.length) return {}
  const data = districtStat.value.map((r) => ({
    name: r.name || store.classNameMap[r.class] || String(r.class),
    value: Number(r.area_km2) || 0,
    itemStyle: { color: store.classColorMap[r.class] || CHART_PALETTE[1] }
  }))
  return {
    tooltip: { trigger: 'item', formatter: '{b}: {c} km² ({d}%)' },
    legend: { orient: 'vertical', right: 10, top: 'middle', textStyle: { color: '#1f2937' } },
    series: [
      {
        type: 'pie',
        radius: ['40%', '68%'],
        center: ['40%', '50%'],
        label: { formatter: '{b}\n{d}%' },
        data
      }
    ]
  }
})

// ---- 参考地类六期对比：分组柱状图 ----
const statsOption = computed(() => {
  if (!statsEpochs.value.length) return {}
  const nameOf = (code) => store.classNameMap[code] || String(code)
  const codes = store.legendClasses.length
    ? store.legendClasses.map((c) => c.code)
    : [10, 20, 30, 40, 50, 60]
  const series = statsEpochs.value.map((ep) => ({
    name: `${ep.year} 年`,
    type: 'bar',
    data: codes.map((code) => {
      const row = (ep.classes || []).find((c) => String(c.class) === String(code))
      return row ? Number(row.area_km2) : null
    })
  }))
  return {
    color: CHART_PALETTE,
    tooltip: { trigger: 'axis', valueFormatter: (v) => (v == null ? '—' : `${Number(v).toLocaleString('zh-CN')} km²`) },
    legend: { top: 0, textStyle: { color: '#1f2937' } },
    grid: { left: 60, right: 20, top: 40, bottom: 30 },
    xAxis: {
      type: 'category',
      data: codes.map(nameOf),
      axisLine: { lineStyle: { color: CHART_AXIS_COLOR } }
    },
    yAxis: {
      type: 'value',
      name: '面积 (km²)',
      splitLine: { lineStyle: { color: CHART_SPLIT_COLOR } }
    },
    series
  }
})

// ---- 地理探测器：按 q 值降序的柱状图 ----
const geoOption = computed(() => {
  const factors = geodetector.value?.factors
  if (!Array.isArray(factors) || !factors.length) return {}
  const sorted = [...factors].sort((a, b) => (b.q_value ?? 0) - (a.q_value ?? 0))
  return {
    tooltip: { trigger: 'axis' },
    grid: { left: 50, right: 30, top: 20, bottom: 60 },
    xAxis: {
      type: 'category',
      data: sorted.map((f) => factorName(f.factor_a) || f.factor_a || String(f.factor_a)),
      axisLabel: { rotate: 30, interval: 0 },
      axisLine: { lineStyle: { color: CHART_AXIS_COLOR } }
    },
    yAxis: { type: 'value', name: 'q 值', min: 0, max: 1, splitLine: { lineStyle: { color: CHART_SPLIT_COLOR } } },
    series: [
      {
        type: 'bar',
        data: sorted.map((f) => Number(f.q_value) || 0),
        itemStyle: { color: '#2166ac' },
        label: { show: true, position: 'top', formatter: '{c}' }
      }
    ]
  }
})

const interactions = computed(() => {
  const arr = geodetector.value?.interactions
  return Array.isArray(arr) ? arr : []
})

async function loadDistrict() {
  try {
    const params = { epoch: epoch.value }
    if (district.value) params.district = district.value
    const data = await api.getLanduseStat(params)
    if (Array.isArray(data)) {
      districtStat.value = data
      districtNote.value = ''
    } else {
      districtStat.value = []
      districtNote.value = (data && data.note) || ''
    }
  } catch (e) {
    console.error('加载区县统计失败：', e)
    districtStat.value = []
    districtNote.value = errorNote(e)
  }
}

async function loadRefStats() {
  try {
    const data = await api.getStats()
    refStats.value = data || null
    refStatsNote.value = ''
  } catch (e) {
    console.error('加载参考地类统计失败：', e)
    refStats.value = null
    refStatsNote.value = errorNote(e)
  }
}

async function loadGeodetector() {
  try {
    const data = await api.getGeodetector({ epoch: geoEpoch.value })
    geodetector.value = data
    geoNote.value = (data && data.note) || ''
  } catch (e) {
    console.error('加载地理探测器失败：', e)
    geodetector.value = null
    geoNote.value = errorNote(e)
  }
}

onMounted(() => {
  loadDistrict()
  loadRefStats()
  loadGeodetector()
})
</script>

<style scoped>
.stats-view {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  align-content: start;
}

.card {
  background: var(--color-panel);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  padding: 14px;
  box-shadow: var(--shadow-sm);
}

.card:last-child {
  grid-column: 1 / -1;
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

.filter-row select {
  padding: 6px 8px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  min-width: 110px;
}

.table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}

.table th,
.table td {
  border: 1px solid var(--color-border);
  padding: 8px 10px;
  text-align: left;
}

.table th {
  background: var(--color-primary-light);
  font-weight: 600;
}

.source-note {
  margin-top: 8px;
  font-size: 11px;
  line-height: 1.6;
  color: var(--color-muted);
}
</style>
