<template>
  <div class="message-row" :class="message.role">
    <div class="avatar">{{ avatarText }}</div>
    <div class="bubble-wrap">
      <div class="meta">
        <span
          v-if="message.role === 'assistant' || message.role === 'agent'"
          class="intent-tag"
          v-show="message.intent"
        >{{ message.intent }}</span>
        <span v-if="message.role === 'agent'" class="agent-tag">人工坐席</span>
        <span class="time">{{ message.time }}</span>
      </div>
      <div class="bubble">{{ message.content }}</div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { Message } from '@/types/chat'

const props = withDefaults(defineProps<{
  message: Message
  userAvatarText?: string
}>(), { userAvatarText: '我' })

const avatarText = computed(() => ({
  user: props.userAvatarText, assistant: '小e', agent: '坐席', system: '系统',
}[props.message.role]))
</script>

<style scoped>
.message-row {
  display: flex;
  gap: 10px;
  margin-bottom: 18px;
  align-items: flex-start;
}
.message-row.user { flex-direction: row-reverse; }
.avatar {
  flex: 0 0 36px;
  width: 36px;
  height: 36px;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 13px;
  background: #409eff;
  color: #fff;
}
.message-row.assistant .avatar { background: #67c23a; }
.message-row.agent .avatar { background: #8b5cf6; }
.message-row.system .avatar { background: #f59e0b; }
.bubble-wrap { max-width: 72%; }
.meta {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 4px;
  font-size: 11px;
  color: #909399;
}
.message-row.user .meta { justify-content: flex-end; }
.intent-tag {
  background: #ecf5ff;
  color: #409eff;
  padding: 1px 6px;
  border-radius: 4px;
}
.bubble {
  padding: 10px 14px;
  border-radius: 12px;
  background: #fff;
  color: #303133;
  line-height: 1.6;
  font-size: 14px;
  white-space: pre-wrap;
  word-break: break-word;
  box-shadow: 0 1px 3px rgba(0,0,0,0.06);
}
.message-row.user .bubble { background: #409eff; color: #fff; }
.message-row.agent .bubble { background: #ede9fe; border-left: 3px solid #8b5cf6; }
.message-row.system .bubble { background: #fef3c7; color: #92400e; font-size: 13px; }
.agent-tag { background: #ede9fe; color: #7c3aed; padding: 1px 6px; border-radius: 4px; }
</style>
