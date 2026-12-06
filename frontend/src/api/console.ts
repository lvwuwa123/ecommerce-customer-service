import axios from 'axios'
import { getToken, clearAuth } from './auth'

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

// 每次请求自动带上后台 token
api.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

// 401 说明 token 失效或未登录：清掉本地凭据并跳回登录页
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err?.response?.status === 401) {
      clearAuth()
      if (!window.location.pathname.startsWith('/login')) {
        window.location.href = '/login'
      }
    }
    return Promise.reject(err)
  }
)

export const consoleApi = {
  async getTickets(params?: { status?: string; priority?: string }) {
    const { data } = await api.get('/console/tickets', { params })
    return data
  },

  async getTicket(ticketNo: string) {
    const { data } = await api.get(`/console/tickets/${ticketNo}`)
    return data
  },

  async claim(ticketNo: string, assignee: string) {
    const { data } = await api.post(`/console/tickets/${ticketNo}/claim`, null, {
      params: { assignee },
    })
    return data
  },

  async reply(ticketNo: string, content: string, assignee?: string) {
    const { data } = await api.post(`/console/tickets/${ticketNo}/reply`, {
      content,
      assignee,
    })
    return data
  },

  async update(ticketNo: string, payload: { status?: string; priority?: string; assignee?: string | null }) {
    const { data } = await api.patch(`/console/tickets/${ticketNo}`, payload)
    return data
  },

  async getStats() {
    const { data } = await api.get('/console/stats')
    return data
  },
}

export default api
