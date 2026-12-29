import axios from 'axios'

// 统一 axios 实例：base /api，经 vite 代理转发到 Flask 后端 http://127.0.0.1:5000
const http = axios.create({
  baseURL: '/api',
  timeout: 30000
})

// 后端直接返回 JSON 体（数组或对象），这里直接透传；错误交由调用方捕获。
http.interceptors.response.use(
  (res) => res.data,
  (err) => Promise.reject(err)
)

/**
 * 判断接口是否「数据缺口」：
 * - 空数组 / 空对象 / null / undefined
 * - 或返回体带有 note 字段（后端约定的「尚未导入」提示）
 * 命中即应交给 EmptyState 组件展示「数据尚未导入，见数据下载指南」，绝不写死假数据。
 */
export function isEmptyData(data) {
  if (data == null) return true
  if (Array.isArray(data)) return data.length === 0
  if (typeof data === 'object') {
    if (data.note != null && data.note !== '') return true
    const keys = Object.keys(data)
    if (keys.length === 0) return true
    // 形如 {items:[], total:0} 之类的分页体也视为空
    const listKey = ['items', 'list', 'rows', 'data', 'results'].find((k) => k in data)
    if (listKey && Array.isArray(data[listKey]) && data[listKey].length === 0) return true
    return false
  }
  return false
}

/**
 * 从 axios 错误里提取后端给出的中文提示（503 等），供 EmptyState 展示真实缺口原因。
 */
export function errorNote(e) {
  const r = e && e.response
  if (!r) return ''
  const d = r.data
  if (d && typeof d === 'object' && d.error) {
    return d.detail ? `${d.error}：${d.detail}` : d.error
  }
  return r.status ? `接口 HTTP ${r.status}` : ''
}

export const api = {
  // ---- 元数据 ----
  getClasses: () => http.get('/meta/classes'),
  getEpochs: () => http.get('/meta/epochs'),
  getDistricts: () => http.get('/meta/districts'),
  getFactors: () => http.get('/meta/factors'),
  getScenarios: () => http.get('/meta/scenarios'),

  // ---- 无 GeoServer 回退：六期真彩色概览 + 参考地类统计 ----
  getOverviews: () => http.get('/overviews'),
  // 目录/图层可能更新（如 OSM 合并、投影修复），加时间戳避免浏览器复用旧 JSON。
  getLayers: () => http.get('/layers', { params: { t: Date.now() } }),
  getStats: () => http.get('/stats'),

  // ---- 土地利用 ----
  getLanduseStat: (params) => http.get('/landuse/stat', { params }),
  getLanduseTransfer: (params) => http.get('/landuse/transfer', { params }),
  getLanduseDynamic: (params) => http.get('/landuse/dynamic', { params }),
  getLanduseLandscape: (params) => http.get('/landuse/landscape', { params }),
  getLanduseHotspot: (params) => http.get('/landuse/hotspot', { params }),

  // ---- 地理数据 ----
  getGeodetector: (params) => http.get('/geodata/geodetector', { params }),
  getGeodataLayers: () => http.get('/geodata/layers'),

  // ---- 多情景模拟 ----
  getDistrictProfiles: () => http.get('/district/profiles'),
  getSimulationScenarios: () => http.get('/simulation/scenarios'),
  getSimulationResult: (params) => http.get('/simulation/result', { params }),
  getSimulationLayers: () => http.get('/simulation/layers'),

  // ---- 后台数据管理 ----
  getDataSources: () => http.get('/admin/data-sources'),
  getRasterAssets: () => http.get('/admin/raster-assets'),
  getSamples: (params) => http.get('/admin/samples', { params })
}

export default api
