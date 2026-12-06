# 电商智能客服 Agent 系统

基于方案文档《Agent项目-电商智能客服》完整复现的生产级系统。

技术栈：**FastAPI + Vue 3 + MySQL + Redis + Milvus + 智谱 GLM + RAG + NLU + ReAct Agent**

---

## 核心能力

| 模块 | 实现 | 说明 |
|---|---|---|
| 意图识别 | 关键词规则 + LLM 融合 | 7 类意图 + 实体抽取（订单号/手机号/价格） |
| 情感分析 | 词典规则 + LLM 兜底 | 积极/中性/消极，驱动差异化回复 |
| RAG 知识增强 | 向量检索 + MySQL 关键词兜底 | Milvus 不可用时自动降级，不中断服务 |
| ReAct Agent | Function Calling + 策略路由 | 6 大工具自动调度 |
| 工具集 | 知识库/订单/商品/退款/转人工/工单 | 全部真实读写数据库 |
| 人工坐席闭环 | 工单队列 + 实时会话 + 回复送达 | 转人工建单 → 坐席回复 → 用户可见 → 关单交回 |
| 前端 | Vue3 + Element Plus + Pinia | 用户对话页 / 坐席工作台 / 数据看板 |
| 数据看板 | 会话/消息/转人工率/意图/情感分布 | 实时统计 |

---

## 快速开始

提供**两种运行模式**，共用同一套代码：

| 模式 | 依赖 | 数据库 | 向量库 | 启动命令 |
|---|---|---|---|---|
| **生产模式**（推荐） | Docker Desktop | MySQL 8.0 | Milvus 2.3.3 | `bash scripts/setup.sh` |
| **本地零 Docker** | Python 3.11 + Node 20 | SQLite | 进程内内存向量 | `bash scripts/run_local.sh` |

### 1. 准备智谱 GLM API Key

系统唯一必需的外部账号。

1. 打开 <https://open.bigmodel.cn> 注册并登录
2. 进入个人中心 → **API Keys** → 创建密钥
3. ⚠️ 选择**「标准 API」**类型（个人套餐/团队套餐的 Key 不通用）
4. **立即复制保存**（只显示一次）

默认模型 `glm-4-flash` 免费；需要更强能力可换 `glm-4-plus` / `glm-4.5-flash`（按量计费）。

> **Key 留空也能跑**：系统自动降级为规则/模板应答（意图走关键词、情感走词典、RAG 从知识库取答案、工具返回真实数据），全程不会出现「模型未配置」的提示。

### 2. 配置环境变量

```bash
cp .env.example .env      # 生产模式
# 或
cp .env.local.example .env  # 本地零 Docker 模式
```

编辑 `.env`，填入 `ZHIPU_API_KEY`。其余项保持默认即可。

### 3. 启动

**生产模式**（Windows 可直接双击 `START.bat`）：

```bash
bash scripts/setup.sh      # 构建 + 启动 + 初始化数据，首次约 5-10 分钟
```

脚本内部依次完成：等待 Docker 引擎就绪（最多 3 分钟）→ 生成 `.env` → 构建并启动 7 个容器 → 等待后端健康检查 → 初始化数据库与知识库向量。

**本地零 Docker 模式**：

```bash
# 首次：建虚拟环境、装依赖
python -m venv .venv
.venv/Scripts/pip install -r backend/requirements.txt   # Windows
# .venv/bin/pip install -r backend/requirements.txt     # macOS / Linux
cd frontend && npm install && cd ..

# 启动：自动初始化数据，同时拉起前后端（Ctrl+C 停止）
bash scripts/run_local.sh
```

子命令：`init`（只初始化数据）、`backend`（只起后端）、`frontend`（只起前端）、`test`（冒烟测试）。

---

## 访问地址

### 生产模式

| 地址 | 用途 |
|---|---|
| <http://localhost> | 用户对话页（走 nginx 网关，推荐） |
| <http://localhost/console> | **人工坐席工作台**（需登录） |
| <http://localhost/dashboard> | 客服数据看板（需登录） |
| <http://localhost/login> | 后台登录页 |
| <http://localhost:3000> | 前端直连（不经网关） |
| <http://localhost:8000/docs> | 后端 Swagger API 文档 |
| <http://localhost:8000/health> | 健康检查 |
| `127.0.0.1:3307` | MySQL（宿主机端口，避开本机已占用的 3306） |

前台与后台是**彻底分开的两套页面**，互相没有跳转入口，只能直接输入地址访问。普通用户只会看到对话界面。

### 后台登录

坐席工作台与数据看板需要登录。首次启动时后端会自动创建后台账号，账号密码来自 `.env`：

```bash
STAFF_USERNAME=agent
STAFF_PASSWORD=agent1234      # 生产环境务必改成强密码
```

登录后签发 JWT（默认有效期 24 小时），前端存在 localStorage；每次进入后台页面会向后端校验一次 token 有效性，账号被停用或删除后旧 token 立即失效。

> 用户侧对话页**不需要登录**，普通用户可以直接提问、转人工。

### 本地模式

| 地址 | 用途 |
|---|---|
| <http://127.0.0.1:3000> | 用户对话页 / 坐席工作台 / 数据看板 |
| <http://127.0.0.1:8000/docs> | 后端 Swagger API 文档 |

---

## 架构

```
                    ┌──────────────────────────────┐
   浏览器 ──80──▶   │  nginx 网关                  │
                    └───┬──────────────────┬───────┘
                        │ /                │ /api/ /docs /health
                        ▼                  ▼
            ┌───────────────────┐  ┌────────────────────┐
            │ frontend (Vue3)   │  │ backend (FastAPI)  │
            │ nginx:80 → 3000   │  │ uvicorn → 8000     │
            └───────────────────┘  └──┬─────┬─────┬─────┘
                                      │     │     │
                    ┌─────────────────┘     │     └──────────────────┐
                    ▼                       ▼                        ▼
          ┌──────────────────┐   ┌──────────────────┐    ┌──────────────────┐
          │ mysql:8.0        │   │ redis:7-alpine   │    │ milvus:v2.3.3    │
          │ 容器3306→宿主3307│   │ 6379             │    │ 19530 / 9091     │
          └──────────────────┘   └──────────────────┘    └────────┬─────────┘
                                                                   │ 元数据
                                                          ┌────────▼─────────┐
                                                          │ etcd:v3.5.5      │
                                                          └──────────────────┘
```

7 个容器在同一个 bridge 网络 `ecs-net` 内按服务名互相解析。

| 容器 | 宿主端口 | 作用 |
|---|---|---|
| nginx | 80 | 统一网关，分发静态页与 API，带 WebSocket 升级头 |
| frontend | 3000 | Vue3 打包产物，自身带 `/api` 兜底转发 |
| backend | 8000 | FastAPI 服务，启动时预热知识库向量 |
| mysql | 3307 | 业务库，utf8mb4，带健康检查 |
| redis | 6379 | 缓存与会话，AOF 持久化 |
| milvus | 19530 / 9091 | 向量检索，standalone + 本地文件存储 |
| etcd | 仅内网 | 存 Milvus 元数据 |

持久化卷：`mysql_data`、`redis_data`、`etcd_data`、`milvus_data`、`backend_logs`

---

## 环境变量

配置在项目根目录 `.env`。关键项：

| 变量 | 说明 |
|---|---|
| `ZHIPU_API_KEY` | 智谱 Key；留空降级为规则应答 |
| `LLM_API_BASE` | `https://open.bigmodel.cn/api/paas/v4`（**末尾是 v4 不是 v1**） |
| `LLM_MODEL` | 默认 `glm-4-flash` |
| `EMBEDDING_PROVIDER` | `local` = 离线哈希向量（无需 key）；填 `zhipu` 用 `embedding-3`，检索质量更好。**切换后必须重灌向量库**（两种向量不能混在同一集合） |
| `EMBEDDING_DIM` | 向量维度，默认 768。智谱 `embedding-3` 默认返回 2048 维，代码会显式传 `dimensions` 对齐此值 |
| `RAG_MIN_SCORE_*` / `RAG_FILTER_THRESHOLD_*` | 检索阈值，按 `LOCAL` / `ZHIPU` 两套向量空间分别标定，一般无需调整 |
| `MYSQL_*` | 库名与账号密码，编排文件用它拼出连接串 |
| `AGENT_MAX_ITERATIONS` / `AGENT_TIMEOUT_SECONDS` | Agent 循环上限与超时 |
| `TRANSFER_NEGATIVE_THRESHOLD` | 负面情绪低于该值自动转人工 |
| `SECRET_KEY` | JWT 签名密钥，**生产环境必须替换为随机值** |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | 登录有效期（分钟），默认 1440（24 小时） |
| `STAFF_USERNAME` / `STAFF_PASSWORD` | 后台坐席账号，首次启动自动创建 |

### ⚠️ `.env` 与 Docker 的覆盖关系

`docker/docker-compose.yml` 中 `backend.environment` **会覆盖** `.env` 里的同名项，包括 `DATABASE_URL`、`REDIS_URL`、`MILVUS_HOST`、`MILVUS_PORT`。

也就是说，**即使 `.env` 里 `DATABASE_URL` 写的是 SQLite，Docker 模式仍然走 MySQL**。真正从 `.env` 生效的只有没被覆盖的项（如智谱 Key）。改配置前先看一眼编排文件。

三个模板文件：

| 文件 | 用途 |
|---|---|
| `.env.example` | 生产模式模板（MySQL + Redis + Milvus） |
| `.env.local.example` | 本地模式模板（SQLite） |
| `.env` | 实际生效配置，**不提交 Git** |

---

## 日常运维

> Windows Git Bash 下执行 `docker compose`，建议前置 `MSYS_NO_PATHCONV=1`（Git Bash 会把 `/app/...` 改写成 Windows 路径）。

```bash
cd docker

# 查看状态
MSYS_NO_PATHCONV=1 docker compose ps

# 看后端日志
MSYS_NO_PATHCONV=1 docker compose logs -f backend

# 改了后端代码 → 重建后端
MSYS_NO_PATHCONV=1 docker compose up -d --build backend

# 改了前端代码 → 必须重建前端（代码打包进镜像，热更新不生效）
MSYS_NO_PATHCONV=1 docker compose up -d --build frontend

# 重启单个服务
MSYS_NO_PATHCONV=1 docker compose restart backend

# 停止全部，保留数据卷
MSYS_NO_PATHCONV=1 docker compose down

# 停止并清空数据（⚠️ 不可逆，会删库和向量库）
MSYS_NO_PATHCONV=1 docker compose down -v
```

### 更新知识库

改完 `knowledge_base/faqs.json` 后重跑导入脚本即可（会重建向量集合），无需重启后端：

```bash
MSYS_NO_PATHCONV=1 docker compose exec -T backend \
  python scripts/import_knowledge.py --file /app/knowledge_base/faqs.json
```

本地开发前端（不进容器，改代码即时生效）：

```bash
cd frontend && npm run dev -- --host 127.0.0.1 --port 3000
```

---

## 测试对话示例

启动后在聊天框输入：

| 输入 | 预期行为 |
|---|---|
| `你好` | LLM 友好问候 |
| `我想查一下我的订单` | 触发 `query_order` 工具，返回演示订单 |
| `有什么优惠活动吗` | 触发 RAG，检索商品/政策知识库 |
| `如何申请退款` | 触发退款工具 + 政策说明 |
| `转人工客服` | 触发 `transfer_human`，**真实创建工单**，返回工单号 + 排队编号 |
| `你们太差了，我要投诉` | 负面情绪 + complaint 意图 → 自动转人工并创建**高优先级**工单 |

也可以点页面顶部的「转人工」按钮，或按 **Alt + H**。

演示账号：`demo / demo1234`；演示订单号：`ORDER202612010001`。

### 人工坐席闭环

转人工后到 `http://localhost/console` 坐席工作台：左侧是工单队列（高优先级排前），点开工单可看到用户原话和完整会话记录，坐席可**接单 → 回复用户 → 标记解决 → 关闭工单**。

- **转人工即建真实工单**：含用户原话、优先级、会话关联；同一会话重复转人工会复用未结工单，不会刷屏
- **人工接管期间机器人静默**：用户再发消息不会收到机器人回复，避免与坐席抢答；用户消息照常落库，坐席后台实时可见
- **回复直送用户**：坐席回复写入 `messages(role=agent)`，用户对话页 3 秒内自动出现紫色「人工坐席」气泡（无需刷新），首次回复自动接单
- **未回复不能关单**：后端返回 400「请先回复用户后再关闭工单」，前端按钮同步禁用
- **关单自动交回**：写入系统通知（工单号 + 已完成处理），会话状态从 `transferred` 恢复为 `active`，机器人自动接管后续提问
- 用户对话页会话 ID 存本地，刷新页面不丢历史；顶部「新对话」可重置会话

### 快捷键

| 页面 | 快捷键 | 作用 |
|---|---|---|
| 用户对话页 | `Ctrl + Enter` | 发送消息 |
| 用户对话页 | `Alt + H` | 转人工 |
| 坐席工作台 | `Ctrl + Enter` | 发送回复 |

---

## 目录结构

```
ecommerce-customer-service/
├── START.bat                 # Windows 双击启动生产模式
├── .env.example              # 生产模式环境变量模板
├── .env.local.example        # 本地模式环境变量模板
├── backend/
│   ├── app/
│   │   ├── core/             # 配置/数据库/安全（自动兼容 MySQL 与 SQLite）
│   │   ├── models/           # SQLAlchemy 模型（8 张表）
│   │   ├── schemas/          # Pydantic schemas
│   │   ├── services/         # LLM/Embedding/RAG/NLU/情感/对话服务
│   │   ├── agents/           # ReAct Agent + 6 大工具 + 提示词
│   │   ├── api/v1/           # REST API + WebSocket（含坐席后台 API）
│   │   └── main.py           # FastAPI 入口（启动时预热向量库）
│   ├── scripts/              # init_db.py / import_knowledge.py
│   └── requirements.txt      # 依赖（关键版本已锁）
├── frontend/                 # Vue3 + Element Plus + Pinia
│   ├── src/views/            # ChatPage / ConsolePage / Dashboard
│   ├── src/components/       # MessageBubble / QuickReply / EmotionIndicator
│   └── nginx.conf            # 前端容器内 nginx（含 /api 兜底转发）
├── docker/
│   ├── docker-compose.yml    # 7 服务编排
│   ├── backend/Dockerfile
│   ├── frontend/Dockerfile   # 多阶段：node 构建 → nginx 提供
│   ├── nginx/nginx.conf      # 网关配置（80 端口）
│   └── init.sql              # MySQL 初始化
├── config/                   # LLM/NLU/RAG/Agent 配置（YAML）
├── knowledge_base/faqs.json  # FAQ 知识库数据源
├── docs/                     # 部署全流程 / 访问地址手册
├── tests/                    # 接口与浏览器实测脚本（口令走环境变量）
└── scripts/
    ├── setup.sh              # Docker 生产模式一键启动
    ├── run_local.sh          # 本地零 Docker 一键启动
    ├── run.sh                # 生产模式运维脚本
    └── test_api.sh           # 冒烟测试
```

---

## 常见问题

**Q：没有 Key 能跑吗？**

能。系统自动切换为本地演示模式：意图走关键词规则、情感走词典、RAG 从知识库取答案、6 大工具直接返回真实数据、通用问候返回能力引导语，全程不会出现「模型未配置」的中断提示。填入 Key 后自动启用 GLM 回复润色与 Function Calling。

**Q：本地模式和 Docker 生产模式怎么切换？**

互不干扰，无需改 `.env`：`bash scripts/run_local.sh` 走本地模式（SQLite + 进程内向量库，监听 3000/8000）；`bash scripts/setup.sh` 走生产模式（MySQL + Milvus，监听 80/3000/8000）。编排文件已为后端容器强制注入 MySQL/Redis/Milvus 连接参数，会覆盖 `.env` 里的 SQLite 配置。代码层自动识别数据库类型并切换连接池参数，两种模式共用同一套业务代码。

**Q：Milvus 启动失败影响使用吗？**

不影响。RAG 服务检测到 Milvus 不可用会自动降级到进程内向量库 + 数据库关键词检索；本地模式启动时会自动把 FAQ 预热进向量库。

**Q：为什么 MySQL 端口是 3307 不是 3306？**

宿主机 3306 常被本机 MySQL 服务占用。容器内仍是 3306，后端经 Docker 内网直连不受影响；只有从宿主机直连时才需要用 3307。若你的机器 3306 空闲，可自行改回。

**Q：为什么没有 MinIO？**

Milvus 改用官方支持的 `COMMON_STORAGETYPE=local` 本地文件存储 + 独立 etcd 容器，功能完整。不用内嵌 etcd 是因为 v2.3.3 镜像内没有 `configs/embedEtcd.yaml`，内嵌模式会直接 panic 退出。

**Q：改了前端代码但页面没变？**

前端是打包进镜像的，必须重建前端容器：`docker compose up -d --build frontend`。

**Q：如何换成 OpenAI / DeepSeek？**

编辑 `.env`：`LLM_API_BASE` 和 `LLM_MODEL` 改为对应平台地址与模型，Key 填到 `ZHIPU_API_KEY` 字段即可（代码层已兼容 OpenAI 协议）。

**Q：容器内执行脚本报路径错误？**

Git Bash 会把 `/app/...` 改写成 Windows 路径。命令前加 `MSYS_NO_PATHCONV=1`。

**Q：后端启动报 `marshmallow` 或 `bcrypt` 相关错误？**

依赖已锁版本：`marshmallow<4.0.0`（pymilvus 2.3.x 依赖的 environs 不兼容 4.x）、`bcrypt==4.0.1`（passlib 1.7.4 不兼容 5.x）。请勿自行升级这两个包。

---

## 实现说明

原方案文档是**设计文档**，代码为示意片段且存在若干不可运行之处，本实现做了以下修正与补齐：

**运行时 bug 修复**

1. `intent_service.py` 中 `_fuse_intents` 引用了被注释掉的 `keyword_intent`（会 NameError）—— 已修正为完整的双策略融合
2. RAG 的 `_mock_search` 写死 2 条结果 —— 已替换为真实向量检索 + 数据库关键词兜底
3. 情感分析、Embedding 服务原文为空 —— 已实现完整逻辑
4. `ProductItem.tags` 类型与数据库 JSON 字符串不匹配（导致 `/product/search` 500）—— 已在 API 层转换
5. 根目录 `.env` 未被读取导致配置静默失效 —— 已修正配置加载路径
6. **`vector_store.search` 的 Milvus 分支每次都失败**：`entity.get("question", "")` 传了默认值，而 pymilvus 的 `Hit.get()` 只接受 key，会抛 TypeError 后被 except 吞掉、静默回退到空的本地库，等于生产模式下 Milvus 形同虚设 —— 已改为 `entity.get("question") or ""`
7. `init_db.py` 用 `parents[2]` 定位知识库，容器内 `WORKDIR=/app` 时会指向 `/` 导致 FAQ 导入失败 —— 改为多候选路径查找（含 `KNOWLEDGE_BASE_FILE` 环境变量）
8. SQLAlchemy async 的 `MissingGreenlet`：`commit()` / `flush()` 后访问 ORM 过期属性会触发异步懒加载 —— 统一改为 commit 前先做属性快照
9. **智谱 `embedding-3` 默认返回 2048 维**，与 768 维的 Milvus 集合直接冲突 —— 请求里显式传 `dimensions=EMBEDDING_DIM` 对齐，并校验返回条数与维度，不符则报错（而不是把错维向量塞进集合）
10. **切换 `EMBEDDING_PROVIDER` 后检索结果全乱**：两种向量空间不能混在同一集合，必须重灌 —— `import_knowledge.py` 重建集合；阈值也按空间分别标定（local 0.3 / zhipu 0.6），因为语义向量的无关相似度（~0.44）已高于旧阈值
11. `/knowledge/add` 只往 MySQL 写记录、不清理 Milvus 侧；反之手工删 MySQL 记录也会留下悬空向量污染检索 —— 需要同时清理两侧

**能力补齐**

- `search_knowledge` 增加**商品库兜底**：FAQ 只覆盖政策类问题，商品参数/价格/库存存在商品表里，因此当向量相似度低于命中阈值时自动改查商品表；`query_product` 也补上了 `description`（续航、材质等参数原先没有输出）
- `intent_service` 补齐 `shipping` / `payment` / `promotion` / `other` 四个意图配置，避免 LLM 在缺少对应 handler 时把「配送时间是多久」误判成查订单
- 补齐「转人工之后」的后台闭环：原实现只把会话改成 `transferred` 并返回随机排队号，`tickets` 表根本没写入。现改为转人工即建真实工单，新增坐席工作台 `/console` 与 5 个后台 API（列表 / 详情 / 接单 / 更新 / 统计）
- 补齐「回复送达用户」的真闭环：坐席回复直送用户对话页，用户端 3 秒轮询 + 会话 ID 本地持久化；关单强制校验已有回复并把会话交回机器人
- 补充了数据模型、演示数据、API 路由、前端工程、Docker 配置等文档未给出的必要部分
- 补齐零 Docker 本地运行通道：SQLite 自动建库、向量库启动预热、无 Key 时的规则式客服回复

**容器化适配**

- `pymilvus 2.3.7` 依赖的 `environs` 不兼容 `marshmallow 4.x`，`passlib 1.7.4` 不兼容 `bcrypt 5.x` —— 在 `requirements.txt` 中锁定版本
- nginx 缺少 `Upgrade` / `Connection` 头导致 WebSocket 经网关不可用 —— 两个 nginx 配置都已补上
- 补 `backend/.dockerignore` 与 `frontend/.dockerignore`（原先会把 `node_modules`、`.venv` 打进构建上下文）
- `setup.sh` 用的 `docker-compose` 命令已废弃 —— 改为自动探测 `docker compose` / `docker-compose`，并加 `MSYS_NO_PATHCONV=1`

---

## 变更说明

各版本的改动、迁移步骤与验证结果见 [CHANGELOG.md](./CHANGELOG.md)。

---

## 安全提示

- `.env` 含真实 API Key，已在 `.gitignore` 中排除，**请勿提交到 Git**
- 若 Key 曾在聊天记录、日志或截图中明文暴露，建议到智谱控制台轮换一次
- **生产部署必须修改** `.env` 中的 `SECRET_KEY`（用 `python -c "import secrets;print(secrets.token_urlsafe(48))"` 生成）、`STAFF_PASSWORD` 与 `MYSQL_ROOT_PASSWORD` / `MYSQL_PASSWORD`
- 坐席工作台 `/console` 与数据看板 `/dashboard` 的**全部接口**均需 JWT 鉴权（`/api/v1/console/*`、`/api/v1/analytics/*`）；用户侧对话接口保持匿名可用
- 权限模型：`users.is_superuser` 标记后台权限，普通用户账号（如演示账号 `demo`）登录后台会被 403 拒绝
- 后台账号无自助注册入口，只能由管理员在数据库中创建或调整权限
