import axios from 'axios'

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 120000,
})

export interface ChatResponse {
  response: string
  session_id: string
  intent?: { intent_code: string; intent_name: string; confidence: number }
  sentiment: string
  sentiment_score: number
  suggested_actions: string[]
}

export const chatApi = {
  async createSession(): Promise<{ session_id: string }> {
    const { data } = await api.post('/chat/session', {})
    return data
  },

  async sendMessage(message: string, sessionId: string): Promise<ChatResponse> {
    const { data } = await api.post('/chat', { message, session_id: sessionId })
    return data
  },

  async getHistory(sessionId: string) {
    const { data } = await api.get(`/chat/history/${sessionId}`)
    return data
  },

  async getSessions() {
    const { data } = await api.get('/chat/sessions')
    return data
  },
}

export default api
