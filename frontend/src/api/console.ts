import axios from 'axios'

const api = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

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
