<template>
  <div class="sim-view">
    <div class="card">
      <h4 class="card-title">2030 多情景土地利用面积对比</h4>
      <p class="nonformal">非正式/演示版：分类 OA/Kappa 未达任务书目标；T4 PLUS 使用抽样 LEAS 训练，三情景面积仅作参考，不作正式规划依据。</p>
      <EmptyState v-if="empty" />
      <ChartPanel v-else :option="option" height="400px" />
    </div>

    <div class="card">
      <h4 class="card-title">情景说明</h4>
      <EmptyState v-if="scenariosEmpty" />
      <table v-else class="table">
        <thead>
          <tr>
            <th>编码</th>
            <th>名称</th>
            <th>说明</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="s in scenarios" :key="s.id">
            <td>{{ s.code }}</td>
            <td>{{ s.name }}</td>
            <td>{{ s.description || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted } from 'vue'
import ChartPanel from '../components/ChartPanel.vue'
import EmptyState from '../components/EmptyState.vue'
import { api, isEmptyData } from '../api/index.js'
import { useLanduseStore } from '../stores/landuse.js'
import { CHART_PALETTE, CHART_AXIS_COLOR, CHART_SPLIT_COLOR } from '../theme.js'

const store = useLanduseStore()

const scenarios = ref([])
const results = ref({}) // { [scenarioCode]: [{class,name,area_km2}] }
const loading = ref(false)

const scenariosEmpty = computed(() => isEmptyData(scenarios.value))
const empty = computed(() => scenariosEmpty.value || isEmptyData(results.value))

const option = computed(() => {
  const codes = Object.keys(results.value).filter((k) => Array.isArray(results.value[k]) && results.value[k].length)
  if (!codes.length) return {}

  // 汇总全部地类编码（跨情景并集），保持稳定顺序
  const classSet = []
  codes.forEach((sc) => {
    results.value[sc].forEach((r) => {
      const code = r.class
      if (!classSet.includes(code)) classSet.push(code)
    })
  })
  const nameOf = (code) => store.classNameMap[code] || String(code)

  const series = codes.map((sc) => {
    const scName = scenarios.value.find((s) => (s.code || s.id) === sc)?.name || sc
    return {
      name: scName,
      type: 'bar',
      data: classSet.map((code) => {
        const row = results.value[sc].find((r) => String(r.class) === String(code))
        return row ? Number(row.area_km2) : 0
      })
    }
  })

  return {
    color: CHART_PALETTE,
    tooltip: { trigger: 'axis' },
    legend: { top: 0, textStyle: { color: '#1f2937' } },
    grid: { left: 60, right: 20, top: 40, bottom: 30 },
    xAxis: {
      type: 'category',
      data: classSet.map(nameOf),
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

async function loadAll() {
  loading.value = true
  try {
    const scs = await api.getSimulationScenarios()
    scenarios.value = Array.isArray(scs) ? scs : []
    const map = {}
    await Promise.all(
      scenarios.value.map(async (s) => {
        const key = s.code || s.id
        try {
          const data = await api.getSimulationResult({ scenario: key })
          map[key] = Array.isArray(data) ? data : []
        } catch (e) {
          map[key] = []
        }
      })
    )
    results.value = map
  } catch (e) {
    console.error('加载情景模拟失败：', e)
    scenarios.value = []
    results.value = {}
  } finally {
    loading.value = false
  }
}

onMounted(loadAll)
</script>

<style scoped>
.sim-view {
  display: grid;
  grid-template-columns: 1fr;
  gap: 12px;
  align-content: start;
  max-width: 1100px;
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

.nonformal {
  background: #fff4e5;
  border: 1px solid #f0b35b;
  color: #8a4b00;
  border-radius: 6px;
  padding: 7px 9px;
  margin-bottom: 10px;
  font-size: 12px;
  line-height: 1.5;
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
</style>
