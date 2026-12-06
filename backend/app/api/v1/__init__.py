"""v1 API 路由集合。"""
from app.api.v1 import (
    chat, intent, agent, order, product, knowledge, analytics, console,
)

__all__ = [
    "chat", "intent", "agent", "order", "product", "knowledge",
    "analytics", "console",
]
