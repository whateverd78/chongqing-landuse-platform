import { defineStore } from 'pinia'
import api from '../api/index.js'
import { LANDUSE_CLASSES } from '../map/map.js'

// 六类地类渲染色属视觉规范（固定，与 README / 部署文档一致），后端 /meta/classes
// 返回的 color 优先覆盖。面积、比例、指数等数值一律取自后端，绝不在此写死。
const fallbackClasses = LANDUSE_CLASSES

export const useLanduseStore = defineStore('landuse', {
  state: () => ({
    classes: [], // [{code,name,color}]          ← /meta/classes
    epochs: [], // [2000, 2005, ...]             ← /meta/epochs
    districts: [], // [{code,name,region_group}] ← /meta/districts
    factors: [], // [{id,name,unit}]             ← /meta/factors
    scenarios: [], // [{id,code,name,description}] ← /meta/scenarios
    currentEpoch: null, // 当前选中的时相
    loading: false,
    loaded: false
  }),
  getters: {
    classColorMap(state) {
      const map = {}
      fallbackClasses.forEach((c) => {
        map[c.code] = c.color
      })
      state.classes.forEach((c) => {
        if (c.color) map[c.code] = c.color
      })
      return map
    },
    classNameMap(state) {
      const map = {}
      fallbackClasses.forEach((c) => {
        map[c.code] = c.name
      })
      state.classes.forEach((c) => {
        if (c.name) map[c.code] = c.name
      })
      return map
    },
    legendClasses(state) {
      return state.classes.length ? state.classes : fallbackClasses
    },
    currentEpochIndex(state) {
      const i = state.epochs.indexOf(state.currentEpoch)
      return i >= 0 ? i : -1
    }
  },
  actions: {
    async loadMeta(force = false) {
      if (this.loaded && !force) return
      this.loading = true
      try {
        const [classes, epochs, districts, factors, scenarios] = await Promise.all([
          api.getClasses(),
          api.getEpochs(),
          api.getDistricts(),
          api.getFactors(),
          api.getScenarios()
        ])
        this.classes = Array.isArray(classes) ? classes : []
        this.epochs = Array.isArray(epochs) ? epochs : []
        this.districts = Array.isArray(districts) ? districts : []
        this.factors = Array.isArray(factors) ? factors : []
        this.scenarios = Array.isArray(scenarios) ? scenarios : []
        // 默认选中最新时相
        if (!this.currentEpoch && this.epochs.length) {
          this.currentEpoch = this.epochs[this.epochs.length - 1]
        }
        this.loaded = true
      } catch (e) {
        console.error('加载元数据失败：', e)
      } finally {
        this.loading = false
      }
    },
    setCurrentEpoch(epoch) {
      this.currentEpoch = epoch
    }
  }
})
