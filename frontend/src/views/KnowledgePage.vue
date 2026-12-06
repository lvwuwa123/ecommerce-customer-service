<template>
  <div class="knowledge-page">
    <header class="page-header">
      <h1>知识库管理</h1>
      <div class="nav">
        <span v-if="staffUser" class="staff-name">{{ staffUser.nickname || staffUser.username }}</span>
        <el-button text @click="$router.push('/console')">坐席后台</el-button>
        <el-button text @click="$router.push('/dashboard')">数据看板</el-button>
        <el-button text @click="$router.push('/users')">用户管理</el-button>
        <el-button text type="danger" @click="logout">退出登录</el-button>
      </div>
    </header>

    <el-tabs v-model="activeTab" class="tabs">
      <!-- ============ 文档上传 ============ -->
      <el-tab-pane label="文档上传" name="upload">
        <div class="card">
          <el-upload
            drag
            action="#"
            :auto-upload="false"
            :show-file-list="false"
            accept=".pdf,.docx"
            :on-change="onFileChange"
            class="uploader"
          >
            <div class="drop-hint">
              <div class="drop-title">把 PDF 或 Word（.docx）拖到这里，或点击选择</div>
              <div class="drop-sub">单个文件不超过 10 MB · 旧版 .doc 请先另存为 .docx</div>
            </div>
          </el-upload>

          <div v-if="selectedFile" class="selected">
            <span class="fname">{{ selectedFile.name }}</span>
            <span class="fsize">{{ (selectedFile.size / 1024).toFixed(1) }} KB</span>
            <el-button text type="danger" size="small" @click="clearFile">移除</el-button>
          </div>

          <el-form label-width="110px" class="opts">
            <el-form-item label="知识分类">
              <el-input v-model="uploadOpts.category" style="width: 240px" placeholder="如：售后政策" />
            </el-form-item>
            <el-form-item label="切块窗口">
              <el-input-number v-model="uploadOpts.window" :min="50" :max="2000" :step="50" />
              <span class="hint">字数，越大片段越完整、检索越粗</span>
            </el-form-item>
            <el-form-item label="重叠字数">
              <el-input-number v-model="uploadOpts.overlap" :min="0" :max="500" :step="10" />
              <span class="hint">相邻片段重叠，避免语义被切断（建议不超过窗口一半）</span>
            </el-form-item>
            <el-form-item label="同名覆盖">
              <el-switch v-model="uploadOpts.replace" />
              <span class="hint">开启后，同名文档的旧片段会被删除并重新切块</span>
            </el-form-item>
          </el-form>

          <el-button
            type="primary"
            :disabled="!selectedFile"
            :loading="uploading"
            @click="submitUpload"
          >
            {{ uploading ? '解析切块中…' : '上传并入库' }}
          </el-button>

          <div v-if="uploadResult" class="result">
            <el-alert type="success" :closable="false" show-icon>
              <template #title>
                {{ uploadResult.source_file }} 入库成功：{{ uploadResult.chunk_count }} 个片段，
                覆盖 {{ uploadResult.page_count }} 页
                <span v-if="uploadResult.replaced_chunks">（已替换旧片段 {{ uploadResult.replaced_chunks }} 条）</span>
              </template>
            </el-alert>
          </div>
        </div>

        <div class="card">
          <div class="card-head">
            <h3>已上传文档</h3>
            <el-button size="small" @click="loadFiles">刷新</el-button>
          </div>
          <el-table :data="files" v-loading="filesLoading" stripe empty-text="还没有上传过文档">
            <el-table-column prop="source_file" label="文件名" min-width="220" />
            <el-table-column label="分类" width="140">
              <template #default="{ row }">{{ row.category || '-' }}</template>
            </el-table-column>
            <el-table-column prop="chunk_count" label="片段数" width="100" />
            <el-table-column prop="page_count" label="页数" width="90" />
            <el-table-column label="操作" width="110" fixed="right">
              <template #default="{ row }">
                <el-button text type="danger" size="small" @click="removeFile(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-tab-pane>

      <!-- ============ 知识条目 ============ -->
      <el-tab-pane label="知识条目" name="items">
        <div class="toolbar">
          <el-input
            v-model="filters.keyword"
            placeholder="搜索问题 / 答案"
            clearable
            style="width: 240px"
            @keyup.enter="applyFilter"
            @clear="applyFilter"
          />
          <el-select v-model="filters.category" style="width: 160px" @change="applyFilter">
            <el-option label="全部分类" value="all" />
            <el-option v-for="c in categories" :key="c" :label="c" :value="c" />
          </el-select>
          <el-select v-model="filters.origin" style="width: 150px" @change="applyFilter">
            <el-option label="全部来源" value="all" />
            <el-option label="手工录入" value="manual" />
            <el-option label="文档切块" value="doc" />
          </el-select>
          <el-button @click="applyFilter">查询</el-button>
          <el-button @click="resetFilters">重置</el-button>
          <div class="spacer" />
          <el-button type="primary" @click="openAdd">手工新增</el-button>
        </div>

        <div class="policy-tip">
          删除会同时清理数据库记录与 Milvus 向量，避免留下悬空向量污染检索结果。
          手工新增的条目会同步写回 knowledge_base/faqs.json，重灌向量库时不会丢失。
        </div>

        <div class="table-card">
          <el-table :data="pagedItems" v-loading="loading" stripe style="width: 100%">
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column label="分类" width="130">
              <template #default="{ row }">{{ row.category || '-' }}</template>
            </el-table-column>
            <el-table-column label="问题 / 片段标题" min-width="240" show-overflow-tooltip>
              <template #default="{ row }">{{ row.question }}</template>
            </el-table-column>
            <el-table-column label="内容" min-width="300" show-overflow-tooltip>
              <template #default="{ row }">{{ row.answer }}</template>
            </el-table-column>
            <el-table-column label="来源" width="200">
              <template #default="{ row }">
                <el-tag v-if="row.source_file" type="success" size="small">
                  {{ row.source_file }} 第{{ row.source_page }}页
                </el-tag>
                <el-tag v-else type="info" size="small">手工录入</el-tag>
              </template>
            </el-table-column>
            <el-table-column label="操作" width="100" fixed="right">
              <template #default="{ row }">
                <el-button text type="danger" size="small" @click="removeItem(row)">删除</el-button>
              </template>
            </el-table-column>
          </el-table>

          <div class="pager">
            <el-pagination
              v-model:current-page="page"
              :page-size="pageSize"
              :total="filteredItems.length"
              layout="total, prev, pager, next"
              @current-change="() => {}"
            />
          </div>
        </div>
      </el-tab-pane>

      <!-- ============ 检索测试 ============ -->
      <el-tab-pane label="检索测试" name="search">
        <div class="card">
          <div class="search-bar">
            <el-input
              v-model="searchQuery"
              placeholder="输入一个问题，看 RAG 能检索到什么"
              clearable
              style="width: 460px"
              @keyup.enter="runSearch"
            />
            <el-input-number v-model="searchTopK" :min="1" :max="10" size="default" />
            <el-button type="primary" :loading="searching" @click="runSearch">检索</el-button>
          </div>

          <div v-if="searched" class="hits">
            <div v-if="!searchHits.length" class="empty">没有命中任何片段</div>
            <div v-for="(hit, i) in searchHits" :key="i" class="hit">
              <div class="hit-head">
                <span class="rank">#{{ i + 1 }}</span>
                <el-tag
                  :type="hit.score >= 0.6 ? 'success' : 'warning'"
                  size="small"
                >
                  相似度 {{ hit.score.toFixed(3) }}
                </el-tag>
                <el-tag v-if="hit.source" type="info" size="small">{{ hit.source }}</el-tag>
                <el-tag v-else type="info" size="small">{{ hit.category || '未分类' }}</el-tag>
              </div>
              <div class="hit-q">{{ hit.question }}</div>
              <div class="hit-a">{{ hit.answer }}</div>
            </div>
            <div v-if="searchHits.length" class="score-tip">
              相似度 ≥ 0.6 视为真正命中知识库；低于 0.6 会走商品库兜底。
            </div>
          </div>
        </div>
      </el-tab-pane>
    </el-tabs>

    <!-- 手工新增弹窗 -->
    <el-dialog v-model="addVisible" title="手工新增知识" width="560px">
      <el-form ref="addFormRef" :model="addForm" :rules="addRules" label-width="80px">
        <el-form-item label="分类">
          <el-input v-model="addForm.category" placeholder="如：退换货政策" />
        </el-form-item>
        <el-form-item label="问题" prop="question">
          <el-input v-model="addForm.question" placeholder="用户会怎么问" />
        </el-form-item>
        <el-form-item label="答案" prop="answer">
          <el-input v-model="addForm.answer" type="textarea" :rows="5" placeholder="标准答复内容" />
        </el-form-item>
        <el-form-item label="关键词">
          <el-input v-model="addForm.keywords" placeholder="空格分隔，用于关键词兜底检索" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="addVisible = false">取消</el-button>
        <el-button type="primary" :loading="saving" @click="submitAdd">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage, ElMessageBox, type FormInstance, type FormRules, type UploadFile } from 'element-plus'
import { knowledgeApi, type KnowledgeItem, type KnowledgeFile, type SearchHit } from '@/api/knowledge'
import { errMsg } from '@/api/users'
import { getStoredUser, clearAuth, type StaffUser } from '@/api/auth'

const router = useRouter()
const staffUser = ref<StaffUser | null>(getStoredUser())
const activeTab = ref('upload')

// ---------- 文档上传 ----------
const selectedFile = ref<File | null>(null)
const uploading = ref(false)
const uploadResult = ref<any>(null)
const uploadOpts = reactive({ category: '文档知识', window: 500, overlap: 80, replace: false })

const files = ref<KnowledgeFile[]>([])
const filesLoading = ref(false)

function onFileChange(file: UploadFile) {
  if (!file.raw) return
  const name = file.name.toLowerCase()
  if (!name.endsWith('.pdf') && !name.endsWith('.docx')) {
    ElMessage.error('只支持 PDF 与 .docx 文件')
    return
  }
  if (file.raw.size > 10 * 1024 * 1024) {
    ElMessage.error('文件超过 10 MB')
    return
  }
  selectedFile.value = file.raw
  uploadResult.value = null
}

function clearFile() {
  selectedFile.value = null
}

async function submitUpload() {
  if (!selectedFile.value) return
  uploading.value = true
  try {
    const res = await knowledgeApi.upload(selectedFile.value, uploadOpts)
    uploadResult.value = res
    ElMessage.success(`入库成功：${res.chunk_count} 个片段`)
    selectedFile.value = null
    await Promise.all([loadFiles(), loadItems()])
  } catch (e: any) {
    ElMessage.error(errMsg(e, '上传失败'))
  } finally {
    uploading.value = false
  }
}

async function loadFiles() {
  filesLoading.value = true
  try {
    files.value = await knowledgeApi.files()
  } catch (e: any) {
    ElMessage.error(errMsg(e, '加载文档列表失败'))
  } finally {
    filesLoading.value = false
  }
}

async function removeFile(row: KnowledgeFile) {
  try {
    await ElMessageBox.confirm(
      `确定删除文档「${row.source_file}」的全部 ${row.chunk_count} 个片段吗？数据库记录与向量会一并清除。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await knowledgeApi.removeFile(row.source_file)
    ElMessage.success('文档已删除')
    await Promise.all([loadFiles(), loadItems()])
  } catch (e: any) {
    ElMessage.error(errMsg(e, '删除失败'))
  }
}

// ---------- 知识条目 ----------
const items = ref<KnowledgeItem[]>([])
const loading = ref(false)
const page = ref(1)
const pageSize = 20
const filters = reactive({ keyword: '', category: 'all', origin: 'all' })

const categories = computed(() => {
  const set = new Set<string>()
  items.value.forEach((i) => { if (i.category) set.add(i.category) })
  return [...set].sort()
})

const filteredItems = computed(() => {
  const kw = filters.keyword.trim().toLowerCase()
  return items.value.filter((i) => {
    if (filters.category !== 'all' && i.category !== filters.category) return false
    if (filters.origin === 'doc' && !i.source_file) return false
    if (filters.origin === 'manual' && i.source_file) return false
    if (kw) {
      const hay = `${i.question} ${i.answer}`.toLowerCase()
      if (!hay.includes(kw)) return false
    }
    return true
  })
})

const pagedItems = computed(() => {
  const start = (page.value - 1) * pageSize
  return filteredItems.value.slice(start, start + pageSize)
})

async function loadItems() {
  loading.value = true
  try {
    items.value = await knowledgeApi.list({ limit: 200 })
  } catch (e: any) {
    ElMessage.error(errMsg(e, '加载知识列表失败'))
  } finally {
    loading.value = false
  }
}

function applyFilter() {
  page.value = 1
}

function resetFilters() {
  filters.keyword = ''
  filters.category = 'all'
  filters.origin = 'all'
  page.value = 1
}

async function removeItem(row: KnowledgeItem) {
  try {
    await ElMessageBox.confirm(
      `确定删除知识「${row.question.slice(0, 30)}」吗？数据库记录与 Milvus 向量会一并清除。`,
      '删除确认',
      { type: 'warning', confirmButtonText: '删除', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    await knowledgeApi.remove(row.id)
    ElMessage.success('已删除')
    if (pagedItems.value.length === 1 && page.value > 1) page.value -= 1
    await Promise.all([loadItems(), loadFiles()])
  } catch (e: any) {
    ElMessage.error(errMsg(e, '删除失败'))
  }
}

// ---------- 手工新增 ----------
const addVisible = ref(false)
const saving = ref(false)
const addFormRef = ref<FormInstance>()
const addForm = reactive({ category: '', question: '', answer: '', keywords: '' })

const addRules: FormRules = {
  question: [{ required: true, message: '请输入问题', trigger: 'blur' }],
  answer: [{ required: true, message: '请输入答案', trigger: 'blur' }],
}

function openAdd() {
  addForm.category = ''
  addForm.question = ''
  addForm.answer = ''
  addForm.keywords = ''
  addVisible.value = true
}

async function submitAdd() {
  if (!addFormRef.value) return
  const ok = await addFormRef.value.validate().catch(() => false)
  if (!ok) return
  saving.value = true
  try {
    const res = await knowledgeApi.add({
      category: addForm.category || undefined,
      question: addForm.question,
      answer: addForm.answer,
      keywords: addForm.keywords || undefined,
    })
    if (res.json_backed_up) {
      ElMessage.success('已新增，并同步写入 faqs.json 备份')
    } else {
      ElMessage.warning('已新增，但未能写入 faqs.json 备份（重灌向量库时可能丢失）')
    }
    addVisible.value = false
    await loadItems()
  } catch (e: any) {
    ElMessage.error(errMsg(e, '新增失败'))
  } finally {
    saving.value = false
  }
}

// ---------- 检索测试 ----------
const searchQuery = ref('')
const searchTopK = ref(3)
const searching = ref(false)
const searched = ref(false)
const searchHits = ref<SearchHit[]>([])

async function runSearch() {
  const q = searchQuery.value.trim()
  if (!q) {
    ElMessage.warning('请输入要检索的问题')
    return
  }
  searching.value = true
  try {
    const res = await knowledgeApi.search(q, searchTopK.value)
    searchHits.value = res.results
    searched.value = true
  } catch (e: any) {
    ElMessage.error(errMsg(e, '检索失败'))
  } finally {
    searching.value = false
  }
}

function logout() {
  clearAuth()
  router.push('/login')
}

onMounted(() => {
  loadFiles()
  loadItems()
})
</script>

<style scoped>
.knowledge-page {
  min-height: 100vh;
  background: #f5f7fa;
  display: flex;
  flex-direction: column;
}

.page-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 12px 24px;
  background: #fff;
  border-bottom: 1px solid #e4e7ed;
  flex-shrink: 0;
}

.page-header h1 {
  margin: 0;
  font-size: 18px;
  font-weight: 500;
}

.page-header .nav {
  display: flex;
  align-items: center;
  gap: 4px;
}

.staff-name {
  font-size: 13px;
  color: #606266;
  margin-right: 8px;
}

.tabs {
  padding: 16px 24px 24px;
}

.card {
  background: #fff;
  border: 1px solid #e4e7ed;
  border-radius: 8px;
  padding: 20px;
  margin-bottom: 16px;
}

.card-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 12px;
}

.card-head h3 {
  margin: 0;
  font-size: 15px;
  font-weight: 500;
}

.uploader :deep(.el-upload-dragger) {
  padding: 28px 20px;
}

.drop-title {
  font-size: 14px;
  color: #303133;
  margin-bottom: 6px;
}

.drop-sub {
  font-size: 12px;
  color: #909399;
}

.selected {
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 10px 14px;
  margin-top: 12px;
  background: #f0f9eb;
  border-radius: 6px;
  font-size: 13px;
}

.selected .fname {
  font-weight: 500;
  color: #303133;
}

.selected .fsize {
  color: #909399;
}

.opts {
  margin-top: 20px;
  max-width: 720px;
}

.hint {
  margin-left: 12px;
  font-size: 12px;
  color: #909399;
}

.result {
  margin-top: 16px;
}

.toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
  flex-wrap: wrap;
}

.toolbar .spacer {
  flex: 1;
}

.policy-tip {
  background: #fdf6ec;
  border: 1px solid #faecd8;
  color: #a87d2a;
  font-size: 13px;
  padding: 8px 14px;
  border-radius: 6px;
  margin-bottom: 12px;
  line-height: 1.6;
}

.table-card {
  background: #fff;
  border: 1px solid #e4e7ed;
  border-radius: 8px;
  padding: 16px;
}

.pager {
  display: flex;
  justify-content: flex-end;
  margin-top: 14px;
}

.search-bar {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 16px;
}

.hits {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.hit {
  border: 1px solid #ebeef5;
  border-radius: 6px;
  padding: 12px 14px;
}

.hit-head {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 8px;
}

.hit-head .rank {
  font-size: 13px;
  font-weight: 500;
  color: #909399;
}

.hit-q {
  font-size: 14px;
  font-weight: 500;
  color: #303133;
  margin-bottom: 6px;
}

.hit-a {
  font-size: 13px;
  color: #606266;
  line-height: 1.7;
  white-space: pre-wrap;
}

.empty {
  text-align: center;
  color: #909399;
  padding: 28px 0;
  font-size: 13px;
}

.score-tip {
  font-size: 12px;
  color: #909399;
  padding-top: 4px;
}
</style>
