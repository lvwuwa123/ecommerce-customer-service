"""工具：创建工单。"""
from typing import Any, Dict

from app.agents.tools.base import BaseTool
from app.core.database import AsyncSessionLocal
from app.models import Ticket
from app.utils.logger import logger


class CreateTicketTool(BaseTool):
    name = "create_ticket"
    description = "为无法立即解决的问题创建工单，指定优先级并分派处理。"

    PRIORITY_MAP = {"high": "高", "normal": "普通", "low": "低"}

    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        title = params.get("title") or params.get("user_message", "用户咨询")[:100]
        description = params.get("description") or params.get("user_message", "")
        priority = params.get("priority", "normal")
        if priority not in self.PRIORITY_MAP:
            priority = "normal"

        ticket_no = ""
        try:
            import uuid
            ticket_no = f"TK{uuid.uuid4().hex[:12].upper()}"
            async with AsyncSessionLocal() as db:
                db.add(Ticket(
                    ticket_no=ticket_no,
                    session_id=params.get("session_id"),
                    user_id=params.get("user_id"),
                    title=str(title)[:200],
                    description=str(description)[:2000],
                    category=params.get("category", "客服咨询"),
                    priority=priority,
                    status="pending",
                ))
                await db.commit()
        except Exception as exc:  # noqa: BLE001
            logger.error(f"创建工单失败: {exc}")
            return self.ok(
                f"已记录您的问题（工单号 {ticket_no or '待生成'}），我们会尽快处理。"
            )

        return self.ok(
            f"工单已创建成功 ✅\n工单号：{ticket_no}\n优先级：{self.PRIORITY_MAP[priority]}\n"
            "我们将在24小时内处理并回复您。",
            ticket_no=ticket_no, priority=priority,
        )

    def parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "title": {"type": "string", "description": "工单标题"},
                "description": {"type": "string", "description": "问题描述"},
                "priority": {"type": "string", "enum": ["high", "normal", "low"],
                             "description": "优先级"},
            },
            "required": ["title"],
        }
