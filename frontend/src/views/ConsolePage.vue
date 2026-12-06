<template>
  <div class="console">
    <header class="console-header">
      <h1>人工坐席工作台</h1>
      <div class="nav">
        <span v-if="staffUser" class="staff-name">{{ staffUser.nickname || staffUser.username }}</span>
        <el-button text @click="$router.push('/dashboard')">数据看板</el-button>
        <el-button text @click="$router.push('/users')">用户管理</el-button>
        <el-button text @click="$router.push('/knowledge')">知识库</el-button>
        <el-button text @click="loadAll">刷新</el-button>
        <el-button text type="danger" @click="logout">退出登录</el-button>
      </div>
    </header>

    <div class="stat-cards">
      <div class="stat" v-for="s in statCards" :key="s.label">
        <div class="stat-label">{{ s.label }}</div>
        <div class="stat-value" :class="s.tone">{{ s.value }}</div>
      </div>
    </div>

    <div class="workspace">
      <aside class="ticket-list">
        <div class="list-head">
          <span>工单队列</span>
          <el-select v-model="statusFilter" size="small" style="width: 110px" @change="loadTickets">
            <el-option label="全部" value="" />
            <el-option label="待处理" value="pending" />
            <el-option label="处理中" value="processing" />
            <el-option label="已解决" value="resolved" />
            <el-option label="已关闭" value="closed" />
          </el-select>
        </div>
        <div v-if="!tickets.length" class="empty">暂无工单</div>
        <div
          v-for="t in tickets"
          :key="t.ticket_no"
          class="ticket-item"
          :class="{ active: current && current.ticket_no === t.ticket_no }"
          @click="openTicket(t.ticket_no)"
        >
          <div class="ticket-top">
            <span class="ticket-no">{{ t.ticket_no }}</span>
            <span class="badge" :class="t.priority">{{ priorityLabel(t.priority) }}</span>
          </div>
          <div class="ticket-title">{{ t.title || t.description || '（无标题）' }}</div>
          <div class="ticket-meta">
            <span class="status" :class="t.status">{{ statusLabel(t.status) }}</span>
            <span v-if="t.assignee">· {{ t.assignee }}</span>
            <span class="time">· {{ shortTime(t.created_at) }}</span>
          </div>
        </div>
      </aside>

      <main class="ticket-detail">
        <div v-if="!current" class="detail-empty">
          <div class="big-icon">🎫</div>
          <p>从左侧选择一个工单，即可直接回复用户</p>
        </div>
        <template v-else>
          <div class="detail-head">
            <div>
              <h2>{{ current.ticket_no }}</h2>
              <div class="detail-sub">
                <span class="badge" :class="current.priority">{{ priorityLabel(current.priority) }}</span>
                <span class="status" :class="current.status">{{ statusLabel(current.status) }}</span>
                <span v-if="current.assignee">坐席：{{ current.assignee }}</span>
                <span>创建于 {{ formatTime(current.created_at) }}</span>
              </div>
            </div>
            <div class="actions">
              <el-button
                v-if="current.status === 'pending'"
                type="primary"
                size="small"
                @click="claim"
              >接单</el-button>
              <el-button
                v-if="current.status === 'processing'"
                type="success"
                size="small"
                :disabled="!hasAgentReply"
                @click="resolve"
              >标记解决</el-button>
              <el-button
                v-if="current.status === 'resolved'"
                type="primary"
                size="small"
                :disabled="!hasAgentReply"
                @click="closeTicket"
              >关闭工单</el-button>
              <el-select
                v-model="current.priority"
                size="small"
                style="width: 96px"
                @change="changePriority"
              >
                <el-option label="低" value="low" />
                <el-option label="普通" value="normal" />
                <el-option label="高" value="high" />
                <el-option label="紧急" value="urgent" />
              </el-select>
            </div>
          </div>

          <!-- 工单元信息默认折叠，把高度让给会话区；需要时点标题展开 -->
          <div v-if="showTicketInfo" class="ticket-info">
            <div class="info-grid">
              <div class="info-cell">
                <span class="info-label">问题分类</span>
                <span>{{ current.category || '-' }}</span>
              </div>
              <div class="info-cell">
                <span class="info-label">转接原因</span>
                <span>{{ current.description || '-' }}</span>
              </div>
              <div class="info-cell">
                <span class="info-label">关联会话</span>
                <span>{{ current.session?.session_id || '-' }}</span>
              </div>
              <div class="info-cell">
                <span class="info-label">用户情绪</span>
                <span>{{ current.session?.last_sentiment || '-' }}</span>
              </div>
            </div>

            <div v-if="current.resolution" class="resolution">
              <span class="info-label">处理结论（已送达用户）</span>
              <div>{{ current.resolution }}</div>
            </div>
          </div>

          <!-- 聊天工作台：会话记录 + 常驻回复框 -->
          <div class="chat-panel">
            <div class="conv-head">
              <div class="conv-head-left">
                <span>会话记录（{{ messages.length }} 条）</span>
                <el-button text size="small" class="info-toggle" @click="showTicketInfo = !showTicketInfo">
                  工单信息 {{ showTicketInfo ? '▴ 收起' : '▾ 展开' }}
                </el-button>
              </div>
              <span class="live"><i class="dot"></i>实时同步</span>
            </div>
            <div ref="convBody" class="conv-body chat-window">
              <div v-if="!messages.length" class="empty">该工单没有关联会话记录</div>
              <MessageBubble
                v-for="m in chatMessages"
                :key="m.id"
                :message="m"
                user-avatar-text="用户"
              />
            </div>

            <div v-if="current.status !== 'closed'" class="reply-box">
              <div class="reply-head">
                <span>直接回复用户 · 消息实时送达对话页</span>
                <el-input v-model="assignee" size="small" style="width: 118px" placeholder="坐席名称" />
              </div>
              <el-input
                v-model="replyText"
                type="textarea"
                :rows="2"
                resize="none"
                placeholder="输入处理意见或解决方案，发送后用户立即可见…（Ctrl + Enter 发送）"
                @keydown.ctrl.enter.prevent="sendReply"
              />
              <div class="reply-actions">
                <span class="reply-hint">首次回复将自动接单 · 关单前至少回复一次</span>
                <el-button
                  type="primary"
                  size="small"
                  :loading="sending"
                  :disabled="!replyText.trim()"
                  @click="sendReply"
                >发送回复</el-button>
              </div>
            </div>
            <div v-else class="closed-tip">工单已关闭，无法继续回复</div>
          </div>
        </template>
      </main>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted, onUnmounted, nextTick } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { consoleApi } from '@/api/console'
import { getStoredUser, clearAuth, type StaffUser } from '@/api/auth'
import MessageBubble from '@/components/MessageBubble.vue'
import type { Message } from '@/types/chat'
import { fmtBeijingTime } from '@/utils/time'

const tickets = ref<any[]>([])
const stats = ref<any>({})
const router = useRouter()
const current = ref<any>(null)
const messages = ref<any[]>([])
const statusFilter = ref('')
const assignee = ref('坐席01')
const replyText = ref('')
const sending = ref(false)
const convBody = ref<HTMLElement | null>(null)
const showTicketInfo = ref(false) // 工单元信息默认折叠，让会话区更大
let pollTimer: number | undefined
let pollTick = 0

const hasAgentReply = computed(
  () => Boolean(current.value?.has_agent_reply || current.value?.resolution)
)

// 与用户侧共用 MessageBubble，把后端会话记录映射成组件所需结构
const chatMessages = computed<Message[]>(() =>
  messages.value.map((m: any, i: number) => ({
    id: `console-${i}`,
    role: ['user', 'assistant', 'agent', 'system'].includes(m.role) ? m.role : 'assistant',
    content: m.content,
    intent: m.intent_code || undefined,
    sentiment: m.sentiment || undefined,
    time: fmtBeijingTime(m.created_at),
  }))
)

const statCards = computed(() => [
  { label: '待处理', value: stats.value.pending ?? 0, tone: 'warn' },
  { label: '处理中', value: stats.value.processing ?? 0, tone: 'info' },
  { label: '已解决', value: stats.value.resolved ?? 0, tone: 'ok' },
  { label: '工单总数', value: stats.value.total ?? 0, tone: '' },
])

function statusLabel(s: string) {
  return { pending: '待处理', processing: '处理中', resolved: '已解决', closed: '已关闭' }[s] || s
}
function priorityLabel(p: string) {
  return { low: '低', normal: '普通', high: '高', urgent: '紧急' }[p] || p
}
function shortTime(v?: string) {
  return v ? v.slice(5, 16) : ''
}
function formatTime(v?: string) {
  return v ? v.replace('T', ' ').slice(0, 19) : '-'
}
function scrollToBottom() {
  nextTick(() => {
    const el = convBody.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

async function loadTickets() {
  const res = await consoleApi.getTickets(statusFilter.value ? { status: statusFilter.value } : undefined)
  tickets.value = res.tickets || []
}
async function loadStats() {
  stats.value = await consoleApi.getStats()
}
async function loadAll() {
  await Promise.all([loadTickets(), loadStats()])
}
async function openTicket(no: string) {
  const d = await consoleApi.getTicket(no)
  current.value = d
  messages.value = d.messages || []
  scrollToBottom()
}
async function refreshCurrent() {
  if (current.value) await openTicket(current.value.ticket_no)
}

// 实时同步：轮询当前会话，用户新发的消息会自动出现；不打断正在输入的回复
async function pollCurrent() {
  if (!current.value) return
  const no = current.value.ticket_no
  const el = convBody.value
  const atBottom = el ? el.scrollHeight - el.scrollTop - el.clientHeight < 80 : true
  try {
    const d = await consoleApi.getTicket(no)
    if (!current.value || current.value.ticket_no !== no) return
    messages.value = d.messages || []
    current.value.status = d.status
    current.value.assignee = d.assignee
    current.value.has_agent_reply = d.has_agent_reply
    current.value.resolution = d.resolution
    if (atBottom) scrollToBottom()
  } catch { /* 轮询失败静默重试 */ }
}

async function claim() {
  await consoleApi.claim(current.value.ticket_no, assignee.value)
  ElMessage.success('已接单')
  await Promise.all([loadAll(), refreshCurrent()])
}
async function sendReply() {
  const content = replyText.value.trim()
  if (!content || !current.value) return
  sending.value = true
  try {
    await consoleApi.reply(current.value.ticket_no, content, assignee.value)
    replyText.value = ''
    ElMessage.success('回复已发送给用户')
    await Promise.all([loadAll(), refreshCurrent()])
    scrollToBottom()
  } finally {
    sending.value = false
  }
}
async function resolve() {
  if (!hasAgentReply.value) {
    ElMessage.warning('请先回复用户，再标记解决')
    return
  }
  await consoleApi.update(current.value.ticket_no, { status: 'resolved' })
  ElMessage.success('已标记解决')
  await Promise.all([loadAll(), refreshCurrent()])
}
async function closeTicket() {
  if (!hasAgentReply.value) {
    ElMessage.warning('请先回复用户后再关闭工单')
    return
  }
  await consoleApi.update(current.value.ticket_no, { status: 'closed' })
  ElMessage.success('工单已关闭，会话已交回机器人')
  await Promise.all([loadAll(), refreshCurrent()])
}
async function changePriority() {
  await consoleApi.update(current.value.ticket_no, { priority: current.value.priority })
  ElMessage.success('优先级已更新')
  await loadTickets()
}

onMounted(() => {
  loadAll()
  pollTimer = window.setInterval(async () => {
    await pollCurrent()
    pollTick += 1
    // 每 3 轮同步一次队列与统计，让新工单自动出现
    if (pollTick % 3 === 0) await loadTickets().then(loadStats).catch(() => {})
  }, 3000)
})
onUnmounted(() => {
  if (pollTimer) window.clearInterval(pollTimer)
})

// 当前登录的坐席账号，用于头部展示
const staffUser = ref<StaffUser | null>(getStoredUser())

function logout() {
  clearAuth()
  ElMessage.success('已退出登录')
  router.replace('/login')
}
</script>

<style scoped>
.console {
  height: 100vh; display: flex; flex-direction: column; overflow: hidden;
  box-sizing: border-box; background: #f5f7fa; color: #1f2937;
}
.console-header {
  display: flex; justify-content: space-between; align-items: center; flex-shrink: 0;
  padding: 10px 24px; background: #fff; border-bottom: 1px solid #e5e7eb;
}
.console-header h1 { font-size: 18px; margin: 0; }
.nav { display: flex; gap: 4px; align-items: center; }
.staff-name {
  font-size: 13px;
  color: #6b7280;
  margin-right: 8px;
  padding-right: 12px;
  border-right: 1px solid #e5e7eb;
}
.stat-cards { display: flex; gap: 10px; padding: 6px 24px; flex-shrink: 0; }
.stat { flex: 1; display: flex; align-items: baseline; justify-content: space-between; background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 4px 14px; }
.stat-label { font-size: 12px; color: #6b7280; }
.stat-value { font-size: 18px; font-weight: 700; }
.stat-value.warn { color: #d97706; }
.stat-value.info { color: #2563eb; }
.stat-value.ok { color: #059669; }
.workspace { display: flex; gap: 12px; padding: 0 24px 12px; flex: 1; min-height: 0; }
.ticket-list {
  width: 330px; flex-shrink: 0; background: #fff; border: 1px solid #e5e7eb;
  border-radius: 8px; overflow: auto;
}
.list-head {
  display: flex; justify-content: space-between; align-items: center;
  padding: 12px; font-weight: 600; border-bottom: 1px solid #eef0f3;
  position: sticky; top: 0; background: #fff; z-index: 1;
}
.ticket-item { padding: 12px; border-bottom: 1px solid #f0f2f5; cursor: pointer; }
.ticket-item:hover { background: #f8fafc; }
.ticket-item.active { background: #eff6ff; border-left: 3px solid #2563eb; }
.ticket-top { display: flex; justify-content: space-between; align-items: center; }
.ticket-no { font-family: monospace; font-size: 12px; color: #6b7280; }
.ticket-title { margin: 6px 0; font-size: 14px; line-height: 1.4; }
.ticket-meta { font-size: 12px; color: #6b7280; }
.time { color: #9ca3af; }
.badge { font-size: 11px; padding: 1px 7px; border-radius: 10px; background: #e5e7eb; }
.badge.high, .badge.urgent { background: #fee2e2; color: #b91c1c; }
.badge.normal { background: #dbeafe; color: #1d4ed8; }
.status { font-size: 11px; }
.status.pending { color: #d97706; }
.status.processing { color: #2563eb; }
.status.resolved, .status.closed { color: #059669; }
.empty { padding: 24px; text-align: center; color: #9ca3af; font-size: 13px; }
.ticket-detail {
  flex: 1; min-width: 0; min-height: 0; display: flex; flex-direction: column;
  background: #fff; border: 1px solid #e5e7eb; border-radius: 8px;
  padding: 8px 16px; overflow: hidden;
}
.detail-empty { height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; color: #9ca3af; }
.big-icon { font-size: 48px; }
.detail-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-shrink: 0; }
.detail-head h2 { font-family: monospace; font-size: 16px; margin: 0 0 4px; }
.detail-sub { display: flex; flex-wrap: wrap; gap: 8px; font-size: 12px; color: #6b7280; align-items: center; }
.actions { display: flex; gap: 6px; flex-shrink: 0; }
.info-grid { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 8px 0; flex-shrink: 0; }
.info-cell { background: #f9fafb; border-radius: 6px; padding: 6px 10px; font-size: 12px; }
.info-label { display: block; color: #6b7280; font-size: 11px; margin-bottom: 2px; }
.resolution { margin-bottom: 8px; background: #f0fdf4; border: 1px solid #bbf7d0; border-radius: 6px; padding: 6px 10px; font-size: 12px; line-height: 1.5; flex-shrink: 0; }

/* 会话区做成主视觉：占满剩余高度，和用户侧对话窗口一致 */
.chat-panel { flex: 1; min-height: 0; display: flex; flex-direction: column; border-top: 1px solid #eef0f3; padding-top: 8px; }
.conv-head { display: flex; justify-content: space-between; align-items: center; font-weight: 600; font-size: 13px; margin-bottom: 8px; flex-shrink: 0; }
.conv-head-left { display: flex; align-items: center; gap: 10px; }
.info-toggle { font-weight: 400; color: #6b7280; }
.live { font-size: 11px; font-weight: 400; color: #059669; display: inline-flex; align-items: center; gap: 5px; }
.live .dot { width: 7px; height: 7px; border-radius: 50%; background: #10b981; box-shadow: 0 0 0 3px rgba(16,185,129,.15); }
.conv-body {
  flex: 1; min-height: 200px; overflow: auto; padding: 12px 16px;
  background: #f5f7fa; border-radius: 8px;
}
/* 收紧坐席侧气泡间距，让同高度能显示更多条（用户侧样式不受影响） */
.conv-body :deep(.message-row) { margin-bottom: 10px; }
.conv-body :deep(.meta) { margin-bottom: 2px; }
.conv-body :deep(.bubble) { padding: 8px 12px; font-size: 13px; }

/* 坐席视角左右对调：用户消息靠左，我方（坐席/机器人小e）消息靠右 —— 仅影响坐席后台 */
.conv-body :deep(.message-row.user) { flex-direction: row; }
.conv-body :deep(.message-row.user .meta) { justify-content: flex-start; }
.conv-body :deep(.message-row.agent),
.conv-body :deep(.message-row.assistant) { flex-direction: row-reverse; }
.conv-body :deep(.message-row.agent .meta),
.conv-body :deep(.message-row.assistant .meta) { justify-content: flex-end; }
.conv-body :deep(.message-row.agent .bubble) { border-left: none; border-right: 3px solid #8b5cf6; }

.reply-box {
  flex-shrink: 0; margin-top: 8px; border-top: 1px solid #ebeef5;
  padding: 10px 4px 0; background: #fff;
}
.reply-head { display: flex; justify-content: space-between; align-items: center; font-weight: 600; font-size: 13px; color: #1d4ed8; margin-bottom: 6px; }
.reply-actions { display: flex; justify-content: space-between; align-items: center; margin-top: 6px; }
.reply-hint { font-size: 11px; color: #9ca3af; }
.closed-tip { flex-shrink: 0; margin-top: 10px; text-align: center; padding: 10px; background: #f9fafb; border-radius: 6px; color: #9ca3af; font-size: 13px; }

/* 极矮视口（预览面板）：收起统计卡并微缩气泡，把高度全部让给会话区，保证能显示 5 条以上 */
@media (max-height: 700px) {
  .stat-cards { display: none; }
  .conv-body { min-height: 240px; padding: 10px 14px; }
  .conv-body :deep(.message-row) { margin-bottom: 6px; gap: 8px; }
  .conv-body :deep(.avatar) { flex-basis: 30px; width: 30px; height: 30px; font-size: 12px; }
  .conv-body :deep(.meta) { margin-bottom: 1px; }
  .conv-body :deep(.bubble) { padding: 6px 11px; line-height: 1.5; }
}
</style>
