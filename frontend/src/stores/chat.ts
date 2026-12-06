import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import { chatApi } from '@/api/chat'
import { fmtBeijingTime } from '@/utils/time'

export interface Message {
  id: string
  role: 'user' | 'assistant' | 'agent' | 'system'
  content: string
  intent?: string
  sentiment?: string
  time: string
}

const SESSION_KEY = 'ecs_chat_session_id'

function fmtTime(v?: string) {
  return fmtBeijingTime(v)
}

export const useChatStore = defineStore('chat', () => {
  const messages = ref<Message[]>([])
  const sessionId = ref('')
  const isLoading = ref(false)
  const currentSentiment = ref<string>('')
  const lastIntent = ref('')
  const suggestedActions = ref<string[]>([])
  const error = ref('')
  let pollTimer: number | undefined

  const messageCount = computed(() => messages.value.length)
  // 会话处于人工接管期间，机器人让位
  const awaitingHuman = computed(() => lastIntent.value === 'human_agent')

  async function loadHistory() {
    if (!sessionId.value) return
    const data = await chatApi.getHistory(sessionId.value)
    const roles = ['user', 'assistant', 'agent', 'system']
    messages.value = (data.messages || []).map((m: any, i: number) => ({
      id: `h-${i}`,
      role: roles.includes(m.role) ? m.role : 'assistant',
      content: m.content,
      intent: m.intent_code,
      sentiment: m.sentiment,
      time: fmtTime(m.created_at),
    }))
  }

  // 轮询拉取坐席回复与关单通知（本地发出的消息按内容去重）
  function startPolling() {
    stopPolling()
    pollTimer = window.setInterval(async () => {
      if (!sessionId.value || isLoading.value) return
      try {
        const data = await chatApi.getHistory(sessionId.value)
        const inbound = (data.messages || []).filter(
          (m: any) =>
            (m.role === 'agent' || m.role === 'system') &&
            !messages.value.some((x) => x.content === m.content)
        )
        if (!inbound.length) return
        for (const m of inbound) {
          messages.value.push({
            id: `srv-${m.created_at || Date.now()}-${messages.value.length}`,
            role: m.role,
            content: m.content,
            time: fmtTime(m.created_at),
          })
          // 关单通知到达后人工服务已结束，恢复机器人与转人工入口
          if (m.role === 'system' && /已关闭/.test(m.content)) lastIntent.value = ''
        }
      } catch {
        // 轮询失败静默重试，不影响用户输入
      }
    }, 3000)
  }

  function stopPolling() {
    if (pollTimer) window.clearInterval(pollTimer)
    pollTimer = undefined
  }

  async function initSession() {
    try {
      const saved = localStorage.getItem(SESSION_KEY)
      if (saved) {
        sessionId.value = saved
        await loadHistory()
      } else {
        const data = await chatApi.createSession()
        sessionId.value = data.session_id
        localStorage.setItem(SESSION_KEY, data.session_id)
      }
      error.value = ''
      startPolling()
    } catch (e: any) {
      error.value = '无法连接服务，请检查后端是否已启动'
    }
  }

  async function sendMessage(content: string) {
    if (!content.trim() || isLoading.value) return
    const text = content.trim()

    messages.value.push({
      id: `u-${Date.now()}`,
      role: 'user',
      content: text,
      time: now(),
    })

    if (!sessionId.value) await initSession()
    isLoading.value = true
    error.value = ''

    try {
      const res = await chatApi.sendMessage(text, sessionId.value)
      // 人工接管期间小e 静默（response 为空）：不显示机器人气泡，等坐席回复
      if (res.response) {
        messages.value.push({
          id: `a-${Date.now()}`,
          role: 'assistant',
          content: res.response,
          intent: res.intent?.intent_name,
          sentiment: res.sentiment,
          time: now(),
        })
      }
      currentSentiment.value = res.sentiment
      lastIntent.value = res.intent?.intent_code || ''
      suggestedActions.value = res.suggested_actions || []
    } catch (e: any) {
      error.value = e.response?.data?.detail || '发送消息失败，请稍后重试'
      messages.value.push({
        id: `e-${Date.now()}`,
        role: 'assistant',
        content: '抱歉，服务暂时不可用，请稍后重试。',
        time: now(),
      })
    } finally {
      isLoading.value = false
    }
  }

  function now() {
    return new Date().toLocaleTimeString('zh-CN', {
      hour: '2-digit', minute: '2-digit',
    })
  }

  return {
    messages, sessionId, isLoading, currentSentiment, lastIntent,
    suggestedActions, error, messageCount, awaitingHuman,
    initSession, sendMessage, stopPolling,
  }
})
