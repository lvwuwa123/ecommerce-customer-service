// 后台用户管理 API：复用 console 的 axios 实例（自动注入 token、401 跳登录）
import api from './console'

export interface ManagedUser {
  id: number
  username: string
  nickname?: string | null
  email?: string | null
  is_active: boolean
  is_superuser: boolean
  created_at?: string | null
  updated_at?: string | null
}

export interface UserListParams {
  keyword?: string
  role?: '' | 'staff' | 'user'
  is_active?: boolean
  limit?: number
  offset?: number
}

export interface UserCreatePayload {
  username: string
  password: string
  nickname?: string
  email?: string
  is_active: boolean
  is_superuser: boolean
}

export interface UserUpdatePayload {
  password?: string
  nickname?: string | null
  email?: string | null
  is_active?: boolean
  is_superuser?: boolean
}

/** 统一取出后端返回的错误文案，方便页面提示 */
export function errMsg(e: any, fallback = '操作失败'): string {
  const detail = e?.response?.data?.detail
  if (!detail) return fallback
  if (typeof detail === 'string') return detail
  // pydantic 校验错误是数组
  if (Array.isArray(detail)) {
    return detail.map((d: any) => d?.msg || JSON.stringify(d)).join('；') || fallback
  }
  return fallback
}

export const usersApi = {
  async list(params?: UserListParams) {
    const { data } = await api.get('/users', { params })
    return data as { users: ManagedUser[]; total: number; limit: number; offset: number }
  },

  async get(id: number) {
    const { data } = await api.get(`/users/${id}`)
    return data as { user: ManagedUser }
  },

  async create(payload: UserCreatePayload) {
    const { data } = await api.post('/users', payload)
    return data as { success: boolean; user: ManagedUser }
  },

  async update(id: number, payload: UserUpdatePayload) {
    const { data } = await api.put(`/users/${id}`, payload)
    return data as { success: boolean; user: ManagedUser }
  },

  // 不提供删除：账号只能停用（is_active=false），历史会话与工单保留。
  // 后端 DELETE /users/{id} 会返回 405 并提示改用停用。
}

export default usersApi
