import axios from 'axios'
import { getToken, clearAuth } from './auth'

// 数据看板专用实例：带后台 token，与用户侧对话接口隔离
const api = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

api.interceptors.request.use((config) => {
  const token = getToken()
  if (token) {
    config.headers.Authorization = `Bearer ${token}`
  }
  return config
})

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

export const analyticsApi = {
  async getOverview() {
    const { data } = await api.get('/analytics/overview')
    return data
  },

  async getIntentDistribution() {
    const { data } = await api.get('/analytics/intent-distribution')
    return data
  },

  async getSentimentDistribution() {
    const { data } = await api.get('/analytics/sentiment-distribution')
    return data
  },

  async getDailyTrend(days = 7) {
    const { data } = await api.get('/analytics/daily-trend', { params: { days } })
    return data
  },
}

export default api
