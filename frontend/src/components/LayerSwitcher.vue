<template>
  <div class="layer-switcher">
    <div v-if="groups.length" class="ls-group">
      <h4 class="ls-title">数据图层</h4>
      <select
        class="ls-select"
        :value="activeGroup"
        @change="$emit('select-group', $event.target.value)"
      >
        <option v-for="g in groups" :key="g.id" :value="g.id">{{ g.label }}</option>
      </select>
      <p v-if="activeGroupNote" class="ls-note">{{ activeGroupNote }}</p>
    </div>

    <div class="ls-group">
      <h4 class="ls-title">时相 / 年份</h4>
      <div class="ls-epochs">
        <button
          v-for="e in yearOptions"
          :key="e"
          type="button"
          class="ls-epoch"
          :class="{ active: e === activeYear }"
          @click="$emit('select-year', e)"
        >
          {{ e }}
        </button>
      </div>
    </div>

    <div v-if="variants.length" class="ls-group">
      <h4 class="ls-title">图层类型</h4>
      <div class="ls-epochs">
        <button
          v-for="v in variants"
          :key="v.id"
          type="button"
          class="ls-epoch"
          :class="{ active: v.id === activeVariant }"
          @click="$emit('select-variant', v.id)"
        >
          {{ v.label }}
        </button>
      </div>
    </div>

    <div v-if="showOverlayControls" class="ls-group">
      <h4 class="ls-title">情景图层</h4>
      <label v-for="s in store.scenarios" :key="s.id" class="ls-scenario">
        <input
          type="checkbox"
          :checked="activeScenarios.includes(s.code || s.id)"
          @change="$emit('toggle-scenario', s, $event.target.checked)"
        />
        <span>{{ s.name }}</span>
      </label>
    </div>

    <div v-if="showOverlayControls" class="ls-group">
      <h4 class="ls-title">参考图层</h4>
      <label class="ls-scenario" title="外轮廓采用与数据掩膜一致的市级边界；38 区县内部界线已做 GCJ-02→WGS84 坐标还原并对齐市级边界">
        <input
          type="checkbox"
          :checked="showBoundary"
          @change="$emit('toggle-boundary', $event.target.checked)"
        />
        <span>行政边界（38 区县）</span>
      </label>
    </div>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useLanduseStore } from '../stores/landuse.js'

const store = useLanduseStore()

const props = defineProps({
  // 图层目录（/api/layers）
  groups: { type: Array, default: () => [] },
  activeGroup: { type: String, default: '' },
  years: { type: Array, default: () => [] },
  activeYear: { type: [Number, String], default: null },
  // 同一图层组内的专题切换（如 OSM 道路/POI/地名/水系）
  variants: { type: Array, default: () => [] },
  activeVariant: { type: String, default: '' },
  // 当前已勾选的情景 code/id 列表
  activeScenarios: { type: Array, default: () => [] },
  // 行政边界图层是否显示
  showBoundary: { type: Boolean, default: true },
  // 3D/来源网页模式下隐藏 2D 情景与边界叠加控制
  showOverlays: { type: Boolean, default: true }
})

defineEmits(['select-group', 'select-year', 'select-variant', 'toggle-scenario', 'toggle-boundary'])

const showOverlayControls = computed(() => props.showOverlays)

const yearOptions = computed(() => {
  const list = props.years && props.years.length ? props.years : store.epochs
  return [...list].sort((a, b) => Number(a) - Number(b))
})

const activeGroupNote = computed(() => {
  const g = props.groups.find((x) => x.id === props.activeGroup)
  return g ? g.note : ''
})
</script>

<style scoped>
.layer-switcher {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.ls-title {
  font-size: 13px;
  color: var(--color-muted);
  margin-bottom: 8px;
  font-weight: 600;
}

.ls-select {
  width: 100%;
  padding: 7px 8px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-panel);
  color: var(--color-text);
  font-size: 12px;
}

.ls-note {
  margin-top: 6px;
  font-size: 11px;
  line-height: 1.55;
  color: var(--color-muted);
}

.ls-epochs {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 6px;
}

.ls-epoch {
  padding: 6px 4px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-panel);
  color: var(--color-text);
  font-size: 12px;
}

.ls-epoch:hover {
  border-color: var(--color-bright);
  color: var(--color-primary);
}

.ls-epoch.active {
  background: var(--color-primary);
  border-color: var(--color-primary);
  color: #ffffff;
}

.ls-scenario {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 5px 0;
  font-size: 13px;
  color: var(--color-text);
  cursor: pointer;
}
</style>
