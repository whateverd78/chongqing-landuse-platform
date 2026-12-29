<template>
  <div class="empty-state">
    <svg class="empty-icon" viewBox="0 0 24 24" width="30" height="30" aria-hidden="true">
      <rect x="3" y="5" width="18" height="14" rx="1.5" fill="none" stroke="currentColor" stroke-width="1.4" />
      <path d="M3 10h18" stroke="currentColor" stroke-width="1.4" />
      <path d="M7 7.5h.01M11 7.5h.01" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
    </svg>
    <p class="empty-title">{{ title || '暂无数据' }}</p>
    <p v-if="hint" class="empty-hint">{{ hint }}</p>
    <p class="empty-guide">数据尚未导入，见数据下载指南</p>
  </div>
</template>

<script setup>
// 数据缺口统一展示组件：接口返回空数组/对象、或带 note 字段时使用。
defineProps({
  title: { type: String, default: '' },
  hint: { type: String, default: '' }
})
</script>

<style scoped>
.empty-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 28px 16px;
  color: var(--color-muted);
  text-align: center;
}

.empty-icon {
  color: var(--color-border-dark);
  margin-bottom: 2px;
}

.empty-title {
  font-size: 14px;
  font-weight: 600;
  color: var(--color-text);
}

.empty-hint {
  font-size: 12px;
}

.empty-guide {
  font-size: 12px;
  color: var(--color-primary);
}
</style>
