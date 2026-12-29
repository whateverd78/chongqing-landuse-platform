<template>
  <div class="admin-view">
    <div class="tabs">
      <button
        v-for="t in tabs"
        :key="t.key"
        type="button"
        class="tab"
        :class="{ active: activeTab === t.key }"
        @click="switchTab(t.key)"
      >
        {{ t.label }}
      </button>
    </div>

    <div class="card">
      <!-- 数据源 -->
      <template v-if="activeTab === 'sources'">
        <h4 class="card-title">数据源</h4>
        <EmptyState v-if="sourcesEmpty" />
        <template v-else>
          <table class="table">
            <thead>
              <tr>
                <th v-for="col in sourceCols" :key="col">{{ col }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in sources" :key="i">
                <td v-for="col in sourceCols" :key="col">{{ cell(row[col]) }}</td>
              </tr>
            </tbody>
          </table>
        </template>
      </template>

      <!-- 栅格资产 -->
      <template v-else-if="activeTab === 'rasters'">
        <h4 class="card-title">栅格资产</h4>
        <EmptyState v-if="rastersEmpty" />
        <template v-else>
          <table class="table">
            <thead>
              <tr>
                <th v-for="col in rasterCols" :key="col">{{ col }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in rasters" :key="i">
                <td v-for="col in rasterCols" :key="col">{{ cell(row[col]) }}</td>
              </tr>
            </tbody>
          </table>
        </template>
      </template>

      <!-- 样本 -->
      <template v-else>
        <h4 class="card-title">样本</h4>
        <EmptyState v-if="samplesEmpty" />
        <template v-else>
          <table class="table">
            <thead>
              <tr>
                <th v-for="col in sampleCols" :key="col">{{ col }}</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(row, i) in sampleRows" :key="i">
                <td v-for="col in sampleCols" :key="col">{{ cell(row[col]) }}</td>
              </tr>
            </tbody>
          </table>
          <div class="pager">
            <button type="button" :disabled="page <= 1" @click="goPage(page - 1)">上一页</button>
            <span>第 {{ page }} 页 / 共 {{ sampleTotal }} 条</span>
            <button type="button" :disabled="page * pageSize >= sampleTotal" @click="goPage(page + 1)">下一页</button>
          </div>
        </template>
      </template>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import EmptyState from '../components/EmptyState.vue'
import { api, isEmptyData } from '../api/index.js'

const tabs = [
  { key: 'sources', label: '数据源' },
  { key: 'rasters', label: '栅格资产' },
  { key: 'samples', label: '样本' }
]

const activeTab = ref('sources')

const sources = ref([])
const rasters = ref([])
const sampleRows = ref([])
const sampleTotal = ref(0)
const page = ref(1)
const pageSize = ref(20)

const sourcesEmpty = computed(() => isEmptyData(sources.value))
const rastersEmpty = computed(() => isEmptyData(rasters.value))
const samplesEmpty = computed(() => isEmptyData(sampleRows.value))

// 通用表格列：取首行的键（后端字段未知时仍可完整展示）
const sourceCols = computed(() => (sources.value[0] ? Object.keys(sources.value[0]) : []))
const rasterCols = computed(() => (rasters.value[0] ? Object.keys(rasters.value[0]) : []))
const sampleCols = computed(() => (sampleRows.value[0] ? Object.keys(sampleRows.value[0]) : []))

// 单元格展示：对象/数组转 JSON，避免直接渲染 [object Object]
function cell(v) {
  if (v == null) return '—'
  if (typeof v === 'object') return JSON.stringify(v)
  return v
}

// 分页体可能直接返回数组，也可能包在 {items/list/rows/data/results} 里
function normalizePage(res) {
  if (Array.isArray(res)) return { rows: res, total: res.length }
  if (res && typeof res === 'object') {
    const rows = res.items || res.list || res.rows || res.data || res.results || []
    const arr = Array.isArray(rows) ? rows : []
    return {
      rows: arr,
      total: res.total ?? arr.length,
      page: res.page,
      page_size: res.page_size
    }
  }
  return { rows: [], total: 0 }
}

async function loadSources() {
  try {
    const data = await api.getDataSources()
    sources.value = Array.isArray(data) ? data : []
  } catch (e) {
    console.error('加载数据源失败：', e)
    sources.value = []
  }
}

async function loadRasters() {
  try {
    const data = await api.getRasterAssets()
    rasters.value = Array.isArray(data) ? data : []
  } catch (e) {
    console.error('加载栅格资产失败：', e)
    rasters.value = []
  }
}

async function loadSamples() {
  try {
    const data = await api.getSamples({ page: page.value, page_size: pageSize.value })
    const { rows, total } = normalizePage(data)
    sampleRows.value = rows
    sampleTotal.value = total
  } catch (e) {
    console.error('加载样本失败：', e)
    sampleRows.value = []
    sampleTotal.value = 0
  }
}

function switchTab(key) {
  activeTab.value = key
  if (key === 'sources') loadSources()
  else if (key === 'rasters') loadRasters()
  else loadSamples()
}

function goPage(p) {
  page.value = p
  loadSamples()
}

onMounted(() => {
  loadSources()
})
</script>

<style scoped>
.admin-view {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.tabs {
  display: flex;
  gap: 8px;
}

.tab {
  padding: 8px 16px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-panel);
  color: var(--color-text);
}

.tab:hover {
  border-color: var(--color-bright);
  color: var(--color-primary);
}

.tab.active {
  background: var(--color-primary);
  border-color: var(--color-primary);
  color: #ffffff;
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
  margin-bottom: 10px;
  color: var(--color-deep);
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
  max-width: 320px;
  word-break: break-all;
}

.table th {
  background: var(--color-primary-light);
  font-weight: 600;
  white-space: nowrap;
}

.pager {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-top: 12px;
  font-size: 13px;
  color: var(--color-muted);
}

.pager button {
  padding: 6px 14px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-panel);
}

.pager button:hover:not(:disabled) {
  border-color: var(--color-bright);
  color: var(--color-primary);
}

.pager button:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
</style>
