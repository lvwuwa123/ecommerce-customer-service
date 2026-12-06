import axios from 'axios'

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

const TOKEN_KEY = 'ecs_staff_token'
const USER_KEY = 'ecs_staff_user'

export interface StaffUser {
  id: number
  username: string
  nickname?: string | null
  email?: string | null
  is_superuser: boolean
}

export function getToken(): string {
  return localStorage.getItem(TOKEN_KEY) || ''
}

export function getStoredUser(): StaffUser | null {
  const raw = localStorage.getItem(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as StaffUser
  } catch {
    return null
  }
}

export function setAuth(token: string, user: StaffUser): void {
  localStorage.setItem(TOKEN_KEY, token)
  localStorage.setItem(USER_KEY, JSON.stringify(user))
}

export function clearAuth(): void {
  localStorage.removeItem(TOKEN_KEY)
  localStorage.removeItem(USER_KEY)
  // 同步清掉路由守卫的校验缓存，否则登出后再登录会被跳过校验
  import('@/router').then((m) => m.resetAuthVerified()).catch(() => {})
}

export const authApi = {
  async login(username: string, password: string) {
    const { data } = await api.post('/auth/login', { username, password })
    setAuth(data.access_token, data.user)
    return data as { access_token: string; token_type: string; user: StaffUser }
  },

  /** 校验本地 token 是否仍然有效（后端会回查数据库，停用/删除账号立即失效） */
  async me() {
    const { data } = await api.get('/auth/me', {
      headers: { Authorization: `Bearer ${getToken()}` },
    })
    return data as { user: StaffUser }
  },
}

export default api
