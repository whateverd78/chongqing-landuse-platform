/**
 * UI 主题常量（与 App.vue 的 CSS 变量保持一致）。
 * 仅供图表等 JS 侧取色，禁止在此引入紫色系。
 */
export const THEME = {
  deep: '#1e3a5f',
  primary: '#2166ac',
  bright: '#4a90d9',
  light: '#eaf2f9',
  text: '#1f2937',
  muted: '#6b7280',
  border: '#d8dee6'
}

/** ECharts 系列取色：蓝色系阶梯（实色，无渐变）。 */
export const CHART_PALETTE = ['#1e3a5f', '#2166ac', '#4a90d9', '#7fb3e4', '#9ec9ef']

/** 通用坐标轴 / 文字颜色。 */
export const CHART_AXIS_COLOR = '#6b7280'
export const CHART_SPLIT_COLOR = '#e3e8ef'
