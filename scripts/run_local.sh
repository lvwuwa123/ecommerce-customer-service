#!/usr/bin/env bash
# 零 Docker 本地运行：SQLite + 进程内向量库 + 可选 LLM Key
# 用法：
#   bash scripts/run_local.sh            # 初始化并同时启动前后台（Ctrl+C 停止）
#   bash scripts/run_local.sh init       # 只初始化数据库与种子数据
#   bash scripts/run_local.sh backend    # 只启动后端
#   bash scripts/run_local.sh frontend   # 只启动前端
#   bash scripts/run_local.sh test       # 冒烟测试
set -e

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

PY="$ROOT/.venv/Scripts/python.exe"
if [ ! -f "$PY" ]; then PY="$ROOT/.venv/bin/python"; fi
if [ ! -f "$PY" ]; then
  echo "未找到虚拟环境，请先执行：python -m venv .venv && .venv/Scripts/pip install -r backend/requirements.txt"
  exit 1
fi

mkdir -p data

if [ ! -f .env ]; then
  cp .env.local.example .env
  echo "已由 .env.local.example 生成本地模式 .env（ZHIPU_API_KEY 留空）"
fi

init_db() {
  echo "=== 初始化数据库与种子数据 ==="
  "$PY" backend/scripts/init_db.py
}

start_backend() {
  echo "=== 启动后端 http://127.0.0.1:8000 ==="
  "$PY" -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
}

start_frontend() {
  echo "=== 启动前端 http://127.0.0.1:3000 ==="
  (cd frontend && npm run dev -- --host 127.0.0.1 --port 3000)
}

case "${1:-start}" in
  init)
    init_db
    ;;
  backend)
    init_db
    start_backend
    ;;
  frontend)
    start_frontend
    ;;
  test)
    bash scripts/test_api.sh
    ;;
  start)
    init_db
    start_backend &
    BACKEND_PID=$!
    start_frontend &
    FRONTEND_PID=$!
    trap 'kill "$BACKEND_PID" "$FRONTEND_PID" 2>/dev/null || true' EXIT INT TERM
    echo ""
    echo "前端聊天页: http://127.0.0.1:3000"
    echo "后端 API  : http://127.0.0.1:8000/docs"
    echo "按 Ctrl+C 停止所有服务"
    wait
    ;;
  *)
    echo "未知命令: $1（可用: start | init | backend | frontend | test）"
    exit 1
    ;;
esac
