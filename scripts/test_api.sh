#!/usr/bin/env bash
BASE=${BASE:-http://127.0.0.1:8000}

echo "=== 健康检查 ==="
curl -s "$BASE/health"; echo

echo "=== 根路径 ==="
curl -s "$BASE/"; echo

echo "=== 创建会话 ==="
SID=$(curl -s -X POST "$BASE/api/v1/chat/session" -H "Content-Type: application/json" -d '{}' | python -c "import sys,json;print(json.load(sys.stdin)['session_id'])")
echo "session_id=$SID"

echo "=== 发送测试消息 ==="
curl -s -X POST "$BASE/api/v1/chat" \
  -H "Content-Type: application/json" \
  -d "{\"message\":\"你好\",\"session_id\":\"$SID\"}"; echo

echo "=== 意图识别 ==="
curl -s -X POST "$BASE/api/v1/intent/recognize" \
  -H "Content-Type: application/json" \
  -d '{"text":"我要查订单"}'; echo

echo "=== 商品搜索 ==="
curl -s -G "$BASE/api/v1/product/search" --data-urlencode "keyword=耳机"; echo

echo "=== 运营概览 ==="
curl -s "$BASE/api/v1/analytics/overview"; echo
