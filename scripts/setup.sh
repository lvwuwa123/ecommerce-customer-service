#!/usr/bin/env bash
set -e

cd "$(dirname "$0")/.."

# 兼容 docker compose（v2 插件）与旧版 docker-compose 可执行文件
if docker compose version >/dev/null 2>&1; then
  DC="docker compose"
elif command -v docker-compose >/dev/null 2>&1; then
  DC="docker-compose"
else
  echo "错误：未检测到 docker compose，请先安装 Docker Desktop"
  exit 1
fi

echo "=== 1. 检查 Docker 引擎 ==="
# Docker Desktop 启动通常要 30-90 秒，启动后引擎还要一会儿才接受请求。
# 开机后直接跑本脚本时，检查一次就退出很容易误判，这里最多等 3 分钟。
if ! docker info >/dev/null 2>&1; then
  echo "Docker 引擎尚未就绪，正在等待（最多 3 分钟）..."
  echo "  如果一直卡住，请先手动打开 Docker Desktop，等它显示 Docker Desktop is running。"
  ready=0
  for i in $(seq 1 36); do
    if docker info >/dev/null 2>&1; then
      ready=1
      break
    fi
    sleep 5
  done
  if [ "$ready" -ne 1 ]; then
    echo "错误：等待超时，Docker 引擎仍未启动。"
    echo "  请手动启动 Docker Desktop，确认界面显示 'Docker Desktop is running' 后重试。"
    exit 1
  fi
  echo "Docker 引擎已就绪"
fi

echo "=== 2. 生成 .env ==="
if [ ! -f .env ]; then
  cp .env.example .env
  echo "已生成 .env，请编辑填入 ZHIPU_API_KEY"
else
  echo ".env 已存在，跳过"
fi

echo "=== 3. 构建并启动（首次构建约需 5-10 分钟）==="
$DC -f docker/docker-compose.yml up -d --build

echo "=== 4. 等待后端就绪 ==="
for i in $(seq 1 60); do
  if curl -sf http://localhost:8000/health >/dev/null 2>&1; then
    echo "后端已就绪"
    break
  fi
  sleep 3
done

echo "=== 5. 初始化数据 ==="
# Git Bash / MSYS 会把 /app/... 改写成 Windows 路径，必须禁用路径转换
export MSYS_NO_PATHCONV=1
$DC -f docker/docker-compose.yml exec -T backend python scripts/init_db.py
$DC -f docker/docker-compose.yml exec -T backend \
  python scripts/import_knowledge.py --file /app/knowledge_base/faqs.json

echo "=== 完成 ==="
echo "前端（推荐，走 nginx 网关）: http://localhost"
echo "前端（直连）:                 http://localhost:3000"
echo "后端 API 文档:                http://localhost:8000/docs"
echo "MySQL（宿主机端口）:          127.0.0.1:3307"
