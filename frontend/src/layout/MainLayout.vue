<template>
  <div class="layout">
    <aside class="sidebar">
      <div class="brand">
        <span class="brand-title">重庆市土地利用变化</span>
        <span class="brand-sub">特征挖掘可视化平台</span>
      </div>
      <nav class="nav">
        <router-link
          v-for="item in navs"
          :key="item.path"
          :to="item.path"
          class="nav-item"
          active-class="active"
        >
          <span class="nav-no">{{ item.no }}</span>
          <span class="nav-label">{{ item.label }}</span>
        </router-link>
      </nav>
    </aside>

    <div class="main">
      <header class="topbar">
        <div class="page-title">{{ currentTitle }}</div>
        <div class="epoch-switch">
          <label>时相</label>
          <select :value="store.currentEpoch" @change="onEpochChange">
            <option v-for="e in store.epochs" :key="e" :value="e">{{ e }} 年</option>
          </select>
        </div>
      </header>
      <main class="content">
        <router-view />
      </main>
    </div>
  </div>
</template>

<script setup>
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { useLanduseStore } from '../stores/landuse.js'

const store = useLanduseStore()
const route = useRoute()

const navs = [
  { no: '01', path: '/map', label: '一张图浏览' },
  { no: '02', path: '/district', label: '区县专题地图' },
  { no: '03', path: '/change', label: '变化监测与特征分析' },
  { no: '04', path: '/stats', label: '专题统计与图表' },
  { no: '05', path: '/simulation', label: '多情景模拟可视化' },
  { no: '06', path: '/admin', label: '后台数据管理' }
]

const currentTitle = computed(() => route.meta?.title || '一张图浏览')

function onEpochChange(e) {
  store.setCurrentEpoch(Number(e.target.value))
}

onMounted(() => {
  store.loadMeta()
})
</script>

<style scoped>
.layout {
  display: flex;
  height: 100%;
}

.sidebar {
  width: 230px;
  flex: 0 0 230px;
  background: var(--color-deep);
  color: #dbe4ee;
  display: flex;
  flex-direction: column;
}

.brand {
  padding: 20px 18px;
  border-bottom: 1px solid rgba(255, 255, 255, 0.1);
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.brand-title {
  font-size: 15px;
  font-weight: 600;
  color: #ffffff;
}

.brand-sub {
  font-size: 12px;
  color: #9fb3c8;
}

.nav {
  padding: 12px 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.nav-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 18px;
  color: #c2d2e1;
  font-size: 14px;
  transition: background 0.15s, color 0.15s;
  border-left: 3px solid transparent;
}

.nav-item:hover {
  background: rgba(255, 255, 255, 0.06);
  color: #ffffff;
}

.nav-item.active {
  background: rgba(74, 144, 217, 0.16);
  color: #ffffff;
  border-left-color: var(--color-bright);
}

.nav-no {
  font-size: 12px;
  color: #7e97b0;
}

.nav-item.active .nav-no {
  color: var(--color-bright);
}

.main {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.topbar {
  height: 52px;
  flex: 0 0 52px;
  background: var(--color-panel);
  border-bottom: 1px solid var(--color-border);
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 0 20px;
}

.page-title {
  font-size: 16px;
  font-weight: 600;
  color: var(--color-deep);
}

.epoch-switch {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--color-muted);
}

.epoch-switch select {
  padding: 6px 10px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-panel);
  color: var(--color-text);
}

.content {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 16px;
}
</style>
