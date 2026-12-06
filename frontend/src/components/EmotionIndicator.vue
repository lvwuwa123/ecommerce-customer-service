<template>
  <div class="emotion" :class="sentiment" v-if="sentiment">
    <span class="emoji">{{ emojiMap[sentiment] || '🤖' }}</span>
    <span>{{ labelMap[sentiment] || '' }}</span>
  </div>
</template>

<script setup lang="ts">
defineProps<{ sentiment: string }>()
const emojiMap: Record<string, string> = {
  positive: '😊', neutral: '🤖', negative: '😔',
}
const labelMap: Record<string, string> = {
  positive: '心情不错', neutral: '情绪平和', negative: '需要关注',
}
</script>

<style scoped>
.emotion {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 16px;
  font-size: 12px;
  background: #f4f4f5;
}
.emotion.positive { background: #f0f9eb; color: #67c23a; }
.emotion.negative { background: #fef0f0; color: #f56c6c; }
</style>
