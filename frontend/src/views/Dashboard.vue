<template>
  <div class="dashboard">
    <header class="dash-header">
      <h1>客服数据看板</h1>
      <div>
        <span v-if="staffUser" class="staff-name">{{ staffUser.nickname || staffUser.username }}</span>
        <el-button text @click="$router.push('/console')">坐席后台</el-button>
        <el-button text @click="$router.push('/users')">用户管理</el-button>
        <el-button text @click="$router.push('/knowledge')">知识库</el-button>
        <el-button text type="danger" @click="logout">退出登录</el-button>
      </div>
    </header>

    <div class="cards">
      <div class="card" v-for="c in cards" :key="c.label">
        <div class="label">{{ c.label }}</div>
        <div class="value">{{ c.value }}</div>
        <div class="hint" v-if="c.hint">{{ c.hint }}</div>
      </div>
    </div>

    <div class="charts">
      <div class="panel">
        <h3>意图分布</h3>
        <div v-for="row in intents" :key="row.intent_code" class="bar-row">
          <span class="bar-label">{{ row.intent_code }}</span>
          <el-progress :percentage="percent(row.count, intentTotal)" :stroke-width="14" />
          <span class="bar-count">{{ row.count }}</span>
        </div>
      </div>

      <div class="panel">
        <h3>情感分布</h3>
        <div v-for="row in sentiments" :key="row.sentiment" class="bar-row">
          <span class="bar-label">{{ sentimentLabel(row.sentiment) }}</span>
          <el-progress :percentage="percent(row.count, sentimentTotal)" :stroke-width="14" />
          <span class="bar-count">{{ row.count }}</span>
        </div>
      </div>
    </div>
  </div>
</template>

<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { analyticsApi } from '@/api/analytics'
import { getStoredUser, clearAuth, type StaffUser } from '@/api/auth'

const router = useRouter()
const staffUser = ref<StaffUser | null>(getStoredUser())

function logout() {
  clearAuth()
  ElMessage.success('已退出登录')
  router.replace('/login')
}

const overview = ref<any>({})
const intents = ref<any[]>([])
const sentiments = ref<any[]>([])

const cards = computed(() => [
  { label: '总会话数', value: overview.value.total_sessions ?? '-' },
  { label: '总消息数', value: overview.value.total_messages ?? '-' },
  {
    label: '转人工率',
    value: overview.value.transfer_rate != null
      ? (overview.value.transfer_rate * 100).toFixed(1) + '%' : '-',
    hint: `${overview.value.transferred_sessions ?? 0} 次转接`,
  },
  { label: '待处理工单', value: overview.value.open_tickets ?? '-' },
])

const intentTotal = computed(() => intents.value.reduce((s, r) => s + r.count, 0))
const sentimentTotal = computed(() => sentiments.value.reduce((s, r) => s + r.count, 0))

function percent(count: number, total: number) {
  return total ? Math.round((count / total) * 100) : 0
}
function sentimentLabel(s: string) {
  return { positive: '积极', neutral: '中性', negative: '消极' }[s] || s
}

onMounted(async () => {
  try {
    const [o, i, s] = await Promise.all([
      analyticsApi.getOverview(),
      analyticsApi.getIntentDistribution(),
      analyticsApi.getSentimentDistribution(),
    ])
    overview.value = o
    intents.value = i
    sentiments.value = s
  } catch (e) { /* ignore */ }
})
</script>

<style scoped>
.dashboard { min-height: 100vh; padding: 24px max(24px, calc((100% - 1100px) / 2)); }
.dash-header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 24px; }
.dash-header h1 { font-size: 20px; font-weight: 500; margin: 0; }
.cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; margin-bottom: 24px; }
.card { background: #fff; padding: 20px; border-radius: 12px; box-shadow: 0 1px 4px rgba(0,0,0,0.05); }
.card .label { color: #909399; font-size: 13px; }
.card .value { font-size: 28px; font-weight: 500; color: #303133; margin-top: 8px; }
.card .hint { color: #a8abb2; font-size: 12px; margin-top: 4px; }
.charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); gap: 16px; }
.panel { background: #fff; padding: 20px; border-radius: 12px; }
.panel h3 { margin: 0 0 16px; font-size: 14px; font-weight: 500; }
.bar-row { display: flex; align-items: center; gap: 12px; margin-bottom: 12px; }
.bar-label { width: 100px; font-size: 12px; color: #606266; flex-shrink: 0; }
.bar-row :deep(.el-progress) { flex: 1; }
.bar-count { width: 30px; text-align: right; font-size: 12px; color: #909399; }
.staff-name {
  font-size: 13px;
  color: #6b7280;
  margin-right: 8px;
  padding-right: 12px;
  border-right: 1px solid #e5e7eb;
}
</style>
