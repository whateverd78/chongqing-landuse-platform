<template>
  <router-view />
</template>

<script setup>
// 根组件：仅承载路由出口，全局基础样式见下方未加 scoped 的 style。
</script>

<style>
/* ---------------------------------------------------------------------------
 * 全局设计变量（蓝色系 · 专业地理信息平台）
 * 规范：实色面板 + 细边框 + 小圆角（4–8px）+ 克制单层阴影；
 *       禁用紫色系、渐变背景、玻璃拟态、超大圆角与多层阴影。
 * ------------------------------------------------------------------------- */
:root {
  /* 主题蓝 */
  --color-deep: #1e3a5f;        /* 深蓝：侧边栏 / 强调标题 */
  --color-primary: #2166ac;     /* 主色：按钮 / 链接 / 选中态 */
  --color-primary-dark: #1b5490;/* 主色悬停/按压 */
  --color-bright: #4a90d9;      /* 亮蓝：高亮 / 焦点 / 次级强调 */
  --color-primary-light: #eaf2f9;/* 浅蓝底：表头 / 选中背景 */

  /* 中性色 */
  --color-bg: #f4f6f9;          /* 页面浅底 */
  --color-panel: #ffffff;       /* 面板实色 */
  --color-border: #d8dee6;      /* 中性灰边框 */
  --color-border-dark: #b9c2cf;
  --color-text: #1f2937;        /* 主文字 */
  --color-muted: #6b7280;       /* 次级文字 */

  /* 语义色（数据口径，非主题色） */
  --color-danger: #d73027;

  /* 圆角与阴影（克制） */
  --radius-sm: 4px;
  --radius-md: 6px;
  --radius-lg: 8px;
  --shadow-sm: 0 1px 2px rgba(30, 58, 95, 0.06);
  --shadow-md: 0 2px 6px rgba(30, 58, 95, 0.1);
}

* {
  box-sizing: border-box;
  margin: 0;
  padding: 0;
}

html,
body,
#app {
  height: 100%;
}

body {
  font-family: 'PingFang SC', 'Microsoft YaHei', 'Helvetica Neue', Arial, sans-serif;
  font-size: 14px;
  line-height: 1.5;
  color: var(--color-text);
  background: var(--color-bg);
  -webkit-font-smoothing: antialiased;
}

a {
  color: inherit;
  text-decoration: none;
}

button {
  font-family: inherit;
  font-size: 14px;
  cursor: pointer;
}

select,
input {
  font-family: inherit;
  font-size: 13px;
  color: var(--color-text);
  background: var(--color-panel);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  padding: 6px 8px;
  outline: none;
}

select:focus,
input:focus {
  border-color: var(--color-bright);
}

/* 全局滚动条：窄、中性灰 */
::-webkit-scrollbar {
  width: 8px;
  height: 8px;
}

::-webkit-scrollbar-thumb {
  background: var(--color-border-dark);
  border-radius: 4px;
}

::-webkit-scrollbar-track {
  background: transparent;
}
</style>
