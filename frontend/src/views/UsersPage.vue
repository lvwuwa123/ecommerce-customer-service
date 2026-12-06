<template>
  <div class="users-page">
    <header class="page-header">
      <h1>用户管理</h1>
      <div class="nav">
        <span v-if="staffUser" class="staff-name">{{ staffUser.nickname || staffUser.username }}</span>
        <el-button text @click="$router.push('/console')">坐席后台</el-button>
        <el-button text @click="$router.push('/dashboard')">数据看板</el-button>
        <el-button text @click="$router.push('/knowledge')">知识库</el-button>
        <el-button text type="danger" @click="logout">退出登录</el-button>
      </div>
    </header>

    <div class="toolbar">
      <el-input
        v-model="filters.keyword"
        placeholder="搜索用户名 / 昵称 / 邮箱"
        clearable
        style="width: 240px"
        @keyup.enter="reload"
        @clear="reload"
      />
      <el-select v-model="filters.role" style="width: 130px" @change="reload">
        <el-option label="全部角色" value="all" />
        <el-option label="后台账号" value="staff" />
        <el-option label="普通用户" value="user" />
      </el-select>
      <el-select v-model="filters.status" style="width: 120px" @change="reload">
        <el-option label="全部状态" value="all" />
        <el-option label="启用" value="active" />
        <el-option label="停用" value="disabled" />
      </el-select>
      <el-button @click="reload">查询</el-button>
      <el-button @click="resetFilters">重置</el-button>
      <div class="spacer" />
      <el-button type="primary" @click="openCreate">新建用户</el-button>
    </div>

    <div class="policy-tip">
      账号不支持删除：离职或废弃的账号请点「停用」，停用后无法登录，历史会话与工单记录完整保留。
    </div>

    <div class="table-card">
      <el-table :data="users" v-loading="loading" stripe style="width: 100%">
        <el-table-column prop="id" label="ID" width="70" />
        <el-table-column prop="username" label="用户名" min-width="130" />
        <el-table-column label="昵称" min-width="120">
          <template #default="{ row }">{{ row.nickname || '-' }}</template>
        </el-table-column>
        <el-table-column label="邮箱" min-width="190">
          <template #default="{ row }">{{ row.email || '-' }}</template>
        </el-table-column>
        <el-table-column label="角色" width="110">
          <template #default="{ row }">
            <el-tag :type="row.is_superuser ? 'warning' : 'info'" size="small">
              {{ row.is_superuser ? '后台账号' : '普通用户' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="状态" width="100">
          <template #default="{ row }">
            <el-tag :type="row.is_active ? 'success' : 'danger'" size="small">
              {{ row.is_active ? '启用' : '停用' }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column label="创建时间" width="160">
          <template #default="{ row }">{{ fmtBeijingDateTime(row.created_at) }}</template>
        </el-table-column>
        <el-table-column label="操作" width="250" fixed="right">
          <template #default="{ row }">
            <el-button text type="primary" size="small" @click="openEdit(row)">编辑</el-button>
            <el-button text type="primary" size="small" @click="openResetPwd(row)">重置密码</el-button>
            <el-button
              text
              :type="row.is_active ? 'danger' : 'success'"
              size="small"
              :disabled="row.id === staffUser?.id"
              :title="row.id === staffUser?.id ? '不能停用当前登录的账号' : ''"
              @click="toggleActive(row)"
            >{{ row.is_active ? '停用' : '启用' }}</el-button>
          </template>
        </el-table-column>
        <template #empty>
          <div class="empty">暂无符合条件的用户</div>
        </template>
      </el-table>

      <div class="pager">
        <span class="total">共 {{ total }} 个用户</span>
        <el-pagination
          v-model:current-page="page"
          :page-size="pageSize"
          :total="total"
          layout="prev, pager, next"
          @current-change="load"
        />
      </div>
    </div>

    <!-- 新建 / 编辑 -->
    <el-dialog
      v-model="dialogVisible"
      :title="editingId ? `编辑用户：${form.username}` : '新建用户'"
      width="460px"
      destroy-on-close
    >
      <el-form ref="formRef" :model="form" :rules="rules" label-width="92px">
        <el-form-item label="用户名" prop="username">
          <el-input
            v-model="form.username"
            :disabled="!!editingId"
            placeholder="3-32 位，字母数字下划线"
            autocomplete="off"
          />
        </el-form-item>
        <el-form-item :label="editingId ? '新密码' : '密码'" prop="password">
          <el-input
            v-model="form.password"
            type="password"
            show-password
            :placeholder="editingId ? '留空表示不修改密码' : '至少 8 位'"
            autocomplete="new-password"
          />
        </el-form-item>
        <el-form-item label="昵称" prop="nickname">
          <el-input v-model="form.nickname" placeholder="选填，如：坐席03" />
        </el-form-item>
        <el-form-item label="邮箱" prop="email">
          <el-input v-model="form.email" placeholder="选填" />
        </el-form-item>
        <el-form-item label="后台权限">
          <el-switch v-model="form.is_superuser" :disabled="isSelf" />
          <span class="hint">开启后可登录坐席后台与数据看板</span>
        </el-form-item>
        <el-form-item label="启用状态">
          <el-switch v-model="form.is_active" :disabled="isSelf" />
          <span class="hint">停用后该账号无法登录，旧的登录令牌立即失效</span>
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submit">保存</el-button>
      </template>
    </el-dialog>

    <!-- 单独重置密码 -->
    <el-dialog v-model="pwdVisible" :title="`重置密码：${pwdTarget?.username || ''}`" width="400px" destroy-on-close>
      <el-form ref="pwdFormRef" :model="pwdForm" :rules="pwdRules" label-width="80px">
        <el-form-item label="新密码" prop="password">
          <el-input v-model="pwdForm.password" type="password" show-password placeholder="至少 8 位" autocomplete="new-password" />
        </el-form-item>
        <el-form-item label="确认密码" prop="confirm">
          <el-input v-model="pwdForm.confirm" type="password" show-password placeholder="再输入一次" autocomplete="new-password" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="pwdVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitResetPwd">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules } from 'element-plus'
import { usersApi, errMsg, type ManagedUser } from '@/api/users'
import { getStoredUser, clearAuth, type StaffUser } from '@/api/auth'
import { fmtBeijingDateTime } from '@/utils/time'

const router = useRouter()
const staffUser = ref<StaffUser | null>(getStoredUser())

const users = ref<ManagedUser[]>([])
const total = ref(0)
const page = ref(1)
const pageSize = 20
const loading = ref(false)
const saving = ref(false)

const filters = reactive({
  keyword: '',
  role: 'all' as 'all' | 'staff' | 'user',
  status: 'all' as 'all' | 'active' | 'disabled',
})

// 新建 / 编辑弹窗
const dialogVisible = ref(false)
const editingId = ref<number | null>(null)
const formRef = ref<FormInstance>()
const form = reactive({
  username: '',
  password: '',
  nickname: '',
  email: '',
  is_superuser: false,
  is_active: true,
})

// 重置密码弹窗
const pwdVisible = ref(false)
const pwdTarget = ref<ManagedUser | null>(null)
const pwdFormRef = ref<FormInstance>()
const pwdForm = reactive({ password: '', confirm: '' })

const isSelf = computed(() => editingId.value !== null && editingId.value === staffUser.value?.id)

const rules: FormRules = {
  username: [
    { required: true, message: '请输入用户名', trigger: 'blur' },
    { pattern: /^[A-Za-z0-9_.\-]{3,32}$/, message: '3-32 位，仅字母数字下划线点中划线', trigger: 'blur' },
  ],
  password: [
    {
      validator: (_r: any, v: string, cb: any) => {
        // 编辑时留空表示不改密码；新建时必填
        if (!editingId.value && !v) return cb(new Error('请输入密码'))
        if (v && v.length < 8) return cb(new Error('密码至少 8 位'))
        cb()
      },
      trigger: 'blur',
    },
  ],
  email: [
    {
      validator: (_r: any, v: string, cb: any) => {
        if (v && !/^[^\s@]+@[^\s@]+$/.test(v.trim())) return cb(new Error('邮箱格式不正确'))
        cb()
      },
      trigger: 'blur',
    },
  ],
}

const pwdRules: FormRules = {
  password: [
    { required: true, message: '请输入新密码', trigger: 'blur' },
    { min: 8, message: '密码至少 8 位', trigger: 'blur' },
  ],
  confirm: [
    {
      validator: (_r: any, v: string, cb: any) => {
        if (v !== pwdForm.password) return cb(new Error('两次输入的密码不一致'))
        cb()
      },
      trigger: 'blur',
    },
  ],
}

async function load() {
  loading.value = true
  try {
    const params: any = {
      limit: pageSize,
      offset: (page.value - 1) * pageSize,
    }
    if (filters.keyword.trim()) params.keyword = filters.keyword.trim()
    if (filters.role !== 'all') params.role = filters.role
    if (filters.status !== 'all') params.is_active = filters.status === 'active'
    const res = await usersApi.list(params)
    users.value = res.users || []
    total.value = res.total || 0
  } catch (e) {
    ElMessage.error(errMsg(e, '加载用户列表失败'))
  } finally {
    loading.value = false
  }
}

function reload() {
  page.value = 1
  load()
}

function resetFilters() {
  filters.keyword = ''
  filters.role = 'all'
  filters.status = 'all'
  reload()
}

function openCreate() {
  editingId.value = null
  Object.assign(form, {
    username: '',
    password: '',
    nickname: '',
    email: '',
    is_superuser: false,
    is_active: true,
  })
  dialogVisible.value = true
}

function openEdit(row: ManagedUser) {
  editingId.value = row.id
  Object.assign(form, {
    username: row.username,
    password: '',
    nickname: row.nickname || '',
    email: row.email || '',
    is_superuser: row.is_superuser,
    is_active: row.is_active,
  })
  dialogVisible.value = true
}

async function submit() {
  if (!formRef.value) return
  const valid = await formRef.value.validate().catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    if (editingId.value === null) {
      await usersApi.create({
        username: form.username.trim(),
        password: form.password,
        nickname: form.nickname.trim() || undefined,
        email: form.email.trim() || undefined,
        is_active: form.is_active,
        is_superuser: form.is_superuser,
      })
      ElMessage.success('用户已创建')
    } else {
      const payload: any = {
        nickname: form.nickname.trim() || null,
        email: form.email.trim() || null,
        is_active: form.is_active,
        is_superuser: form.is_superuser,
      }
      // 留空表示不改密码
      if (form.password) payload.password = form.password
      await usersApi.update(editingId.value, payload)
      ElMessage.success('用户信息已更新')
    }
    dialogVisible.value = false
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e, '保存失败'))
  } finally {
    saving.value = false
  }
}

function openResetPwd(row: ManagedUser) {
  pwdTarget.value = row
  pwdForm.password = ''
  pwdForm.confirm = ''
  pwdVisible.value = true
}

async function submitResetPwd() {
  if (!pwdFormRef.value || !pwdTarget.value) return
  const valid = await pwdFormRef.value.validate().catch(() => false)
  if (!valid) return

  saving.value = true
  try {
    await usersApi.update(pwdTarget.value.id, { password: pwdForm.password })
    ElMessage.success(`已重置 ${pwdTarget.value.username} 的密码`)
    pwdVisible.value = false
  } catch (e) {
    ElMessage.error(errMsg(e, '重置密码失败'))
  } finally {
    saving.value = false
  }
}

async function toggleActive(row: ManagedUser) {
  const next = !row.is_active
  try {
    await ElMessageBox.confirm(
      next
        ? `确定启用账号「${row.username}」吗？启用后该账号可以重新登录。`
        : `确定停用账号「${row.username}」吗？停用后该账号无法登录、已登录的令牌立即失效；历史会话与工单记录会完整保留。`,
      next ? '启用确认' : '停用确认',
      { type: next ? 'info' : 'warning', confirmButtonText: next ? '启用' : '停用', cancelButtonText: '取消' }
    )
  } catch {
    return
  }
  try {
    await usersApi.update(row.id, { is_active: next })
    ElMessage.success(next ? '账号已启用' : '账号已停用，历史记录已保留')
    await load()
  } catch (e) {
    ElMessage.error(errMsg(e, next ? '启用失败' : '停用失败'))
  }
}

function logout() {
  clearAuth()
  ElMessage.success('已退出登录')
  router.replace('/login')
}

onMounted(load)
</script>

<style scoped>
.users-page {
  min-height: 100vh;
  background: #f5f7fa;
  color: #1f2937;
  display: flex;
  flex-direction: column;
}
.page-header {
  display: flex; justify-content: space-between; align-items: center;
  padding: 10px 24px; background: #fff; border-bottom: 1px solid #e5e7eb; flex-shrink: 0;
}
.page-header h1 { font-size: 18px; margin: 0; }
.nav { display: flex; gap: 4px; align-items: center; }
.staff-name {
  font-size: 13px; color: #6b7280; margin-right: 8px; padding-right: 12px;
  border-right: 1px solid #e5e7eb;
}
.toolbar {
  display: flex; gap: 8px; align-items: center; flex-wrap: wrap;
  padding: 12px 24px; flex-shrink: 0;
}
.toolbar .spacer { flex: 1; }
.policy-tip {
  margin: 0 24px 10px; padding: 8px 12px; font-size: 12px; color: #92400e;
  background: #fffbeb; border: 1px solid #fde68a; border-radius: 6px; flex-shrink: 0;
}
.table-card {
  flex: 1; margin: 0 24px 24px; background: #fff; border: 1px solid #e5e7eb;
  border-radius: 8px; padding: 8px 12px 12px; overflow: auto;
}
.pager {
  display: flex; justify-content: space-between; align-items: center;
  margin-top: 12px; padding: 0 4px;
}
.pager .total { font-size: 12px; color: #9ca3af; }
.empty { padding: 24px; color: #9ca3af; font-size: 13px; }
.hint { margin-left: 10px; font-size: 12px; color: #9ca3af; }
</style>
