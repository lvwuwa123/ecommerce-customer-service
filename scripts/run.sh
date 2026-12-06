#!/usr/bin/env bash
set -e

COMPOSE="docker-compose -f docker/docker-compose.yml"

case "${1:-start}" in
  start)
    echo "启动全部服务..."
    $COMPOSE up -d
    ;;
  build)
    echo "重新构建并启动..."
    $COMPOSE up -d --build
    ;;
  stop)
    echo "停止服务..."
    $COMPOSE down
    ;;
  restart)
    echo "重启服务..."
    $COMPOSE restart
    ;;
  logs)
    $COMPOSE logs -f ${2:-backend}
    ;;
  status)
    $COMPOSE ps
    ;;
  init)
    echo "初始化数据库种子数据..."
    $COMPOSE exec backend python scripts/init_db.py
    echo "导入知识库到向量库..."
    $COMPOSE exec backend python scripts/import_knowledge.py --file /app/knowledge_base/faqs.json
    ;;
  *)
    echo "用法: ./scripts/run.sh {start|build|stop|restart|logs|status|init}"
    exit 1
    ;;
esac
