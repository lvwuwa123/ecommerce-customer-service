import { createRouter, createWebHistory } from 'vue-router'
import ChatPage from '@/views/ChatPage.vue'
import Dashboard from '@/views/Dashboard.vue'
import ConsolePage from '@/views/ConsolePage.vue'
import UsersPage from '@/views/UsersPage.vue'
import KnowledgePage from '@/views/KnowledgePage.vue'
import LoginPage from '@/views/LoginPage.vue'
import { getToken, getStoredUser, clearAuth } from '@/api/auth'
import { authApi } from '@/api/auth'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'chat', component: ChatPage },
    { path: '/login', name: 'login', component: LoginPage },
    // meta.requiresAuth：进入前必须持有有效后台 token
    { path: '/dashboard', name: 'dashboard', component: Dashboard, meta: { requiresAuth: true } },
    { path: '/console', name: 'console', component: ConsolePage, meta: { requiresAuth: true } },
    { path: '/users', name: 'users', component: UsersPage, meta: { requiresAuth: true } },
    { path: '/knowledge', name: 'knowledge', component: KnowledgePage, meta: { requiresAuth: true } },
  ],
})

// 避免同一会话内每次跳转都打一次 /auth/me；登出时必须调用 resetAuthVerified()
let verified = false

/** 登出或 token 失效后调用，使下次进入后台页面时重新向后端校验 */
export function resetAuthVerified(): void {
  verified = false
}

router.beforeEach(async (to) => {
  if (!to.meta.requiresAuth) return true

  if (!getToken()) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }

  // 首次进入后台页面时向后端确认 token 仍然有效（账号被停用/删除会立即失效）
  if (!verified) {
    try {
      await authApi.me()
      verified = true
    } catch {
      clearAuth()
      return { path: '/login', query: { redirect: to.fullPath } }
    }
  }
  return true
})

export default router
