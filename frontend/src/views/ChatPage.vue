<template>
  <div class="chat-page">
    <header class="chat-header">
      <div class="header-left">
        <div class="bot-avatar">小e</div>
        <div>
          <div class="bot-name">智能客服小e</div>
          <div class="status">
            <span class="dot" :class="{ human: store.awaitingHuman }"></span>
            {{ store.awaitingHuman ? '人工服务中' : '在线' }}
          </div>
        </div>
      </div>
      <div class="header-right">
        <el-button
          text
          class="human-entry"
          :disabled="store.awaitingHuman"
          :title="store.awaitingHuman ? '人工服务中' : '转人工客服（快捷键 Alt + H）'"
          @click="sendHuman"
        >👤 转人工</el-button>
        <el-button text @click="newChat">新对话</el-button>
      </div>
    </header>

    <EmotionIndicator :sentiment="store.currentSentiment" />

    <div class="messages" ref="container">
      <div v-if="!store.messages.length" class="welcome">
        <div class="welcome-icon">🤖</div>
        <h2>您好，我是智能客服小e</h2>
        <p>我可以帮您查询订单、了解商品信息、解答售后问题等</p>
        <div class="quick-services">
          <el-button
            v-for="s in quickServices"
            :key="s.code"
            @click="send(s.text)"
          >{{ s.icon }} {{ s.name }}</el-button>
        </div>
      </div>

      <MessageBubble
        v-for="m in store.messages"
        :key="m.id"
        :message="m"
      />

      <div v-if="store.isLoading" class="typing">
        <span></span><span></span><span></span>
      </div>
    </div>

    <QuickReply :replies="store.suggestedActions" @select="send" />

    <div v-if="store.error" class="error-bar">{{ store.error }}</div>

    <div class="input-area">
      <el-input
        v-model="input"
        type="textarea"
        :rows="2"
        placeholder="输入您的问题...（Ctrl+Enter 发送，Alt+H 转人工）"
        @keydown.enter.ctrl.prevent="send()"
      />
      <el-button type="primary" :loading="store.isLoading" @click="send()">
        发送
      </el-button>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, onMounted, onUnmounted, nextTick, watch } from 'vue'
import { useChatStore } from '@/stores/chat'
import MessageBubble from '@/components/MessageBubble.vue'
import QuickReply from '@/components/QuickReply.vue'
import EmotionIndicator from '@/components/EmotionIndicator.vue'

const store = useChatStore()
const input = ref('')
const container = ref<HTMLElement>()

const quickServices = [
  { code: 'order', icon: '📦', name: '查订单', text: '我想查一下我的订单' },
  { code: 'product', icon: '🛍️', name: '商品咨询', text: '有什么优惠活动吗' },
  { code: 'refund', icon: '💰', name: '退款退货', text: '如何申请退款' },
  { code: 'human', icon: '👤', name: '转人工', text: '转人工客服' },
]

async function send(text?: string) {
  const content = text || input.value.trim()
  if (!content) return
  input.value = ''
  await store.sendMessage(content)
  await nextTick()
  scrollToBottom()
}

function scrollToBottom() {
  if (container.value) container.value.scrollTop = container.value.scrollHeight
}

async function newChat() {
  store.stopPolling()
  localStorage.removeItem('ecs_chat_session_id')
  await store.initSession()
  await nextTick()
  scrollToBottom()
}

// 转人工：对话过程中随时可点，人工服务中时不重复触发
function sendHuman() {
  if (store.awaitingHuman) return
  send('转人工客服')
}

// 键盘快捷键 Alt + H 转人工（输入框聚焦时也可触发）
function onKeydown(e: KeyboardEvent) {
  if (e.altKey && (e.key === 'h' || e.key === 'H')) {
    e.preventDefault()
    sendHuman()
  }
}

// 坐席回复 / 关单通知是异步到达的，新消息到达时自动滚动到底部
watch(() => store.messages.length, () => nextTick(scrollToBottom))

onMounted(async () => {
  await store.initSession()
  window.addEventListener('keydown', onKeydown)
  await nextTick()
  scrollToBottom()
})
onUnmounted(() => {
  store.stopPolling()
  window.removeEventListener('keydown', onKeydown)
})
</script>

<style scoped>
.chat-page {
  display: flex;
  flex-direction: column;
  height: 100vh;
  max-width: 860px;
  margin: 0 auto;
  background: #f5f7fa;
  box-shadow: 0 0 20px rgba(0,0,0,0.05);
}
.chat-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 14px 20px;
  background: #fff;
  border-bottom: 1px solid #ebeef5;
}
.header-left { display: flex; align-items: center; gap: 12px; }
.header-right { display: flex; align-items: center; gap: 4px; }
.human-entry { color: #8b5cf6; font-weight: 500; }
.bot-avatar {
  width: 42px; height: 42px; border-radius: 50%;
  background: linear-gradient(135deg, #409eff, #67c23a);
  color: #fff; display: flex; align-items: center; justify-content: center;
  font-size: 14px; font-weight: 500;
}
.bot-name { font-size: 15px; font-weight: 500; color: #303133; }
.status { font-size: 12px; color: #909399; display: flex; align-items: center; gap: 4px; margin-top: 2px; }
.dot { width: 7px; height: 7px; background: #67c23a; border-radius: 50%; }
.dot.human { background: #8b5cf6; }
.messages { flex: 1; overflow-y: auto; padding: 20px; }
.welcome { text-align: center; padding: 50px 20px; }
.welcome-icon { font-size: 48px; }
.welcome h2 { font-size: 18px; font-weight: 500; color: #303133; margin: 16px 0 8px; }
.welcome p { color: #909399; font-size: 13px; }
.quick-services { display: flex; flex-wrap: wrap; gap: 10px; justify-content: center; margin-top: 24px; }
.typing { display: flex; gap: 4px; padding: 12px 16px; background: #fff; border-radius: 12px; width: fit-content; }
.typing span { width: 7px; height: 7px; background: #c0c4cc; border-radius: 50%; animation: bounce 1.4s infinite; }
.typing span:nth-child(2) { animation-delay: 0.2s; }
.typing span:nth-child(3) { animation-delay: 0.4s; }
@keyframes bounce { 0%,80%,100% { transform: scale(0.6); } 40% { transform: scale(1); } }
.error-bar { padding: 8px 20px; background: #fef0f0; color: #f56c6c; font-size: 12px; }
.input-area { display: flex; gap: 10px; padding: 14px 20px; background: #fff; border-top: 1px solid #ebeef5; align-items: flex-end; }
.input-area :deep(.el-textarea) { flex: 1; }
</style>
