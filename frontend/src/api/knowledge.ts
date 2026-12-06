// 知识库管理 API：复用 console 的 axios 实例（自动注入 token、401 跳登录）
import api from './console'

export interface KnowledgeItem {
  id: number
  category?: string | null
  question: string
  answer: string
  keywords?: string | null
  hit_count: number
  enabled: number
  source_file?: string | null
  source_page?: number | null
  chunk_index?: number | null
}

export interface KnowledgeFile {
  source_file: string
  category?: string | null
  chunk_count: number
  page_count: number
}

export interface UploadResult {
  success: boolean
  source_file: string
  category: string
  chunk_count: number
  page_count: number
  replaced_chunks: number
  chunks: KnowledgeItem[]
}

export interface SearchHit extends KnowledgeItem {
  score: number
  source?: string
}

export const knowledgeApi = {
  async list(params?: { limit?: number; offset?: number; category?: string; source_file?: string }) {
    const { data } = await api.get('/knowledge/list', { params })
    return data as KnowledgeItem[]
  },

  async files() {
    const { data } = await api.get('/knowledge/files')
    return data as KnowledgeFile[]
  },

  async search(query: string, topK = 5) {
    const { data } = await api.post('/knowledge/search', null, {
      params: { query, top_k: topK },
    })
    return data as { query: string; results: SearchHit[]; total: number }
  },

  async add(payload: { category?: string; question: string; answer: string; keywords?: string }) {
    const { data } = await api.post('/knowledge/add', payload)
    return data as KnowledgeItem & { json_backed_up: boolean }
  },

  async upload(
    file: File,
    options: { category?: string; window?: number; overlap?: number; replace?: boolean },
  ) {
    const form = new FormData()
    form.append('file', file)
    form.append('category', options.category ?? '文档知识')
    form.append('window', String(options.window ?? 500))
    form.append('overlap', String(options.overlap ?? 80))
    form.append('replace', String(options.replace ?? false))
    const { data } = await api.post('/knowledge/upload', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
      timeout: 180000,
    })
    return data as UploadResult
  },

  async remove(id: number) {
    const { data } = await api.delete(`/knowledge/${id}`)
    return data as { success: boolean; id: number; deleted: number }
  },

  async removeFile(filename: string) {
    const { data } = await api.delete(`/knowledge/file/${encodeURIComponent(filename)}`)
    return data as { success: boolean; source_file: string; deleted: number }
  },
}

export default knowledgeApi
