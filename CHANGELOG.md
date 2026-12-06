# 变更说明

本文件记录本仓库自首次提交以来的主要改动。格式参考 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/)，
按日期倒序排列，每条注明对应提交。

---

## 2026-12-06

### 知识库：文档上传（PDF / Word）+ 来源溯源 + 修复两处既有缺陷 — `c32f71d`

知识库不再只能手工维护 FAQ，现在可以直接上传文档。

**新增能力**

- **文档解析**：新增 `backend/app/services/document_service.py`
  - PDF（`pypdf`）逐页抽取文本，保留页码
  - Word（`python-docx`）抽取段落与表格内容
  - 固定窗口 + 重叠切块，默认窗口 500 / 重叠 80；断点优先落在句末标点，避免把句子截断
  - 重叠超过窗口一半直接拒绝（实测 `window=100 / overlap=99` 会切出 490 个碎片）
- **来源溯源**：每个片段记录 `source_file` / `source_page` / `chunk_index`，MySQL 与 Milvus schema 同步新增字段。
  检索结果与 GLM 上下文都携带出处，回答末尾自动附「（来源：xxx 第 N 页）」
- **上传接口** `POST /knowledge/upload`：multipart，限制单文件 10 MB、最多 500 片段；
  同名文档默认返回 409，`replace=true` 时先删旧片段再重新切块；所有写操作整组 `require_staff` 鉴权
- **删除接口**：新增 `DELETE /knowledge/{id}` 与 `DELETE /knowledge/file/{filename}`
  （路由顺序已处理：`/file/` 必须注册在 `/{item_id}` 之前，否则会被解析成 `item_id="file"`）
- **前端** `/knowledge` 页面：文档上传（拖拽、参数可调、结果提示）、已上传文档列表、
  知识条目（搜索 / 分类 / 来源筛选 / 分页 / 删除）、检索测试（相似度着色、来源标签、阈值说明）；
  坐席工作台、数据看板、用户管理三处头部均加入口

**修复的既有缺陷**

- `/knowledge/add` 只写 MySQL，下次重灌向量库必丢 → 现在同步追加回 `knowledge_base/faqs.json`
  （加锁 + 原子写 + question 去重）；目录只读时降级为 warning 并在响应里返回 `json_backed_up=false`，不阻塞入库。
  `docker/docker-compose.yml` 中 `knowledge_base` 挂载由 `:ro` 改为可写
- 删除知识只删 MySQL、留下悬空向量污染检索 → 新增 `vector_store.delete()`，
  删除时同时清理 Milvus 与进程内本地库；向量删除失败也继续删 MySQL，避免记录无法清理

**顺带修正**

- `vector_id` 原为 `idx + question` 哈希，重复上传同一文档会撞主键 → 改为 UUID
- Milvus 集合字段变更不可 ALTER，提供两个脚本：
  - `backend/scripts/migrate_knowledge_source.py`：幂等迁移 MySQL 来源字段
  - `backend/scripts/rebuild_vector_store.py`：重建 Milvus 集合并从 MySQL 全量回灌，保留来源字段与上传文档

**验证**

- Word 2 页 → 2 片段（含表格内容）；PDF 2 页 → 2 片段，页码逐页正确
- 检索命中上传文档并正确引用出处
- 重复上传 409、无 token 401、损坏 PDF / 不支持格式 / 旧版 `.doc` / 空文件 / 重叠过大均返回明确中文提示
- 删除后 MySQL 与 Milvus 两侧残留均为 0；`add` 写回 json 成功
- 既有 12 条 FAQ 检索分数不变（0.745 / 0.763 / 0.766）

---

### Embedding 切换到智谱 `embedding-3` — `80d34d9`

**修复的前置问题**

- `_encode_zhipu` 未传 `dimensions`，智谱 `embedding-3` 默认返回 2048 维，与 768 维的 Milvus 集合直接冲突 →
  现显式传 `dimensions=EMBEDDING_DIM`，并校验返回条数与维度，不符即报错（避免错维向量写入集合）
- 原实现失败时逐批回落本地向量，会让同一集合混入两种向量空间 → 改为整体回落并打 ERROR 日志
- 按 32 条/批分片，规避接口单次 input 上限

**阈值按向量空间分别标定**（`config.py` 新增 `RAG_*` 四项）

| provider | 真命中 | 无关 | 命中线 |
|---|---|---|---|
| `local`（字符哈希向量） | ≥ 0.35 | ≤ 0.25 | 0.3（不变） |
| `zhipu`（语义向量） | ≥ 0.65 | ≤ 0.56 | **0.6** |

不调整的话，无关问题（如「今天天气怎么样」0.44）会被误判为命中知识库，商品库兜底永远不触发。

**验证**（已重灌 Milvus 集合，12 条 FAQ）

- 命中类 7/7 过线（0.65 ~ 0.81），无关类 4/4 正确排除（0.44 ~ 0.56）
- 语义泛化生效：「快递啥时候能到」→ 配送时间 0.712（字面几乎不重合）
- RAG、语义泛化、商品兜底、订单工具、转人工建单、人工接管静默全链路回归通过
- 智谱接口异常时整体回落本地向量且维度一致

> 注意：`local` 与 `zhipu` 两种向量空间不可混用，切换 provider 后必须重灌向量库。

---

## 2026-12-05

### 用户管理测试脚本入库并脱敏 — `042c746`、`329f599`

新增 `tests/` 目录，三个脚本均无需额外依赖：

- `test_users_api.py`：接口级实测（32 项），覆盖鉴权、列表/搜索/筛选/分页、创建、更新、重置密码、
  停用后旧 token 失效、历史会话与工单保留、DELETE 必须 405 等约束
- `tmp_test_users_api.py`：初版 CRUD 覆盖（33 项），保留作回归
- `cdp_users_verify.mjs`：浏览器实测（CDP 驱动本机 Chrome，Node 22+），覆盖登录、列表、新建、编辑、
  重置密码弹窗、无删除按钮、策略提示、停用/启用切换
- `cdp_users_clean_check.mjs`：干净浏览器环境验证未登录被拦到登录页、用户侧仍可匿名访问

**安全处理**：坐席账号密码一律从环境变量 `STAFF_USERNAME` / `STAFF_PASSWORD` 读取，不写死在代码里；
Chrome 路径、站点地址、输出目录均可用环境变量覆盖。`.gitignore` 忽略测试产物（`tests/.cdp-profile*/`、`tests/*.png`）。

---

### 坐席账号创建脚本 — `71a2020`

新增 `backend/scripts/create_staff.py`，避免直接改数据库：

- 账号不存在则创建（`is_superuser=True`、`is_active=True`）
- 已存在只补权限，不覆盖已有密码；加 `--force` 才重置密码
- 密码长度 < 8 直接拒绝

容器内执行需带 `PYTHONPATH=/app`：

```bash
docker cp backend/scripts/create_staff.py ecs-backend:/app/scripts/create_staff.py
docker exec -w /app ecs-backend env PYTHONPATH=/app \
    python scripts/create_staff.py <用户名> <密码> [显示名]
```

---

### 坐席后台新增用户管理（只停用、不删除） — `d036c80`

后端新增 `/api/v1/users`，整组强制后台鉴权（router 级 `require_staff`）：

- 列表（关键字搜用户名/昵称/邮箱，`role=staff|user`、`is_active` 筛选，`limit/offset` 分页）
- 详情、创建（201）、部分更新（含重置密码）
- `DELETE` 固定返回 405：账号只增不删，一律改为停用，历史会话与工单完整保留

**安全约束**

- 响应不含密码哈希；用户名创建后不可改
- 不能停用或取消当前登录账号的后台权限
- 不能把最后一个启用中的后台账号停用或降权
- 用户名 3–32 位（字母数字下划线点中划线）、密码 ≥ 8 位、邮箱格式校验；重名/重邮箱返回 409

前端新增 `/users` 页面（表格、搜索、角色/状态筛选、分页、新建/编辑、重置密码、停用/启用切换与二次确认），
坐席工作台与数据看板头部加入口，并附「账号不支持删除」的策略提示条。

**验证**：接口 19/19 通过（DELETE 405、停用后登录 403 且旧 token 立即 401、停用后会话历史与关联工单仍可查询）；
浏览器实测全流程正常。

---

### 坐席工作台与数据看板增加登录鉴权 — `2cf35eb`

**后端**

- 新增 `/api/v1/auth` 登录接口（JWT）与 `/auth/me` 校验接口
- 新增 `require_staff` 依赖：无 token / token 无效 / 无后台权限分别返回 401 / 401 / 403
- `console` 与 `analytics` 两个路由组整体挂载鉴权依赖，新增接口不会漏校验
- `require_staff` 每次请求回查数据库，账号停用后旧 token 立即失效
- `SECRET_KEY` 改为从配置读取（原先硬编码在代码里）
- 启动时按 `.env` 的 `STAFF_USERNAME` / `STAFF_PASSWORD` 自动创建后台账号

**前端**

- 新增登录页 `/login`，含表单校验与错误提示
- 路由守卫保护 `/console` 与 `/dashboard`，未登录跳转并携带 `redirect`
- 首次进入后台页面向后端校验 token；登出时重置校验缓存
- `console` / `analytics` 两个 axios 实例自动注入 token，401 自动清凭据并跳登录
- 两个后台页面增加当前坐席名展示与「退出登录」按钮

用户侧对话页保持匿名可用，不受影响。

---

### 初始版本 — `a6f6a06`、`2f100d3`

电商智能客服 Agent 系统首次提交（FastAPI + Vue3 + Milvus + 智谱 GLM）：

- 意图识别（关键词规则 + LLM 融合，7 类意图 + 实体抽取）
- 情感分析（词典规则 + LLM 兜底，驱动差异化回复）
- RAG 知识增强（Milvus 向量检索 + MySQL 关键词兜底，自动降级）
- ReAct Agent（Function Calling + 策略路由，6 大工具真实读写数据库）
- 人工坐席闭环（转人工建单 → 坐席回复 → 用户可见 → 关单交回）
- 数据看板（会话 / 转人工率 / 意图 / 情感分布实时统计）
- 两种运行模式：Docker 7 容器生产模式；SQLite + 进程内向量库的零 Docker 本地模式

同期补充 MIT 许可证。

---

## 升级与迁移提示

从旧版本升级到最新代码时，按需执行：

1. **首次引入鉴权**：在 `.env` 中设置 `SECRET_KEY`、`STAFF_USERNAME`、`STAFF_PASSWORD`，
   或用 `create_staff.py` 手动创建坐席账号
2. **切换 Embedding provider**（`local` ↔ `zhipu`）：必须重灌向量库，两种向量空间不可混用
3. **启用文档上传**：MySQL 需迁移来源字段（`migrate_knowledge_source.py`），
   Milvus 集合需重建并回灌（`rebuild_vector_store.py`）；`rebuild_vector_store.py` 会保留已上传文档片段，
   而 `import_knowledge.py` 只重灌 `faqs.json` 中的手工 FAQ
4. **Docker 部署**：`knowledge_base` 目录需可写挂载（`docker-compose.yml` 已改为可写）

## 安全须知

- `.env` 含真实 API Key，已在 `.gitignore` 中排除，**请勿提交到 Git**
- 若 API Key 曾在聊天记录、日志或截图中明文暴露，建议到智谱控制台轮换一次
- **生产部署必须修改** `.env` 中的 `SECRET_KEY`、`STAFF_PASSWORD` 与 `MYSQL_ROOT_PASSWORD` / `MYSQL_PASSWORD`
- 测试脚本中的账号口令均从环境变量读取，仓库内不含明文密码
