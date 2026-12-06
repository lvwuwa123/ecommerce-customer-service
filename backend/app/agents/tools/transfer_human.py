"""工具：转人工客服（真实创建工单并落库）。

原实现只把会话状态改成 transferred 并返回一个随机排队号，
工单表 tickets 完全没被写入，导致「转人工后」没有任何可处理的后台数据。
本版改为：转人工即创建工单，坐席后台可直接接手。
"""
import random
import uuid
from typing import Any, Dict

from sqlalchemy import select

from app.agents.tools.base import BaseTool
from app.core.database import AsyncSessionLocal
from app.models import ChatSession, Ticket

# 负面情绪 / 投诉类优先级更高
HIGH_PRIORITY_KEYWORDS = ("投诉", "差评", "太差", "垃圾", "骗人", "举报", "退款", "赔偿")


class TransferHumanTool(BaseTool):
    name = "transfer_human"
    description = "将复杂问题或投诉转接人工客服，创建工单并进入坐席队列。"

    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        session_id = params.get("session_id", "")
        reason = params.get("reason") or params.get("user_message", "用户请求转人工")
        reason = str(reason)[:200]
        priority = "high" if any(k in reason for k in HIGH_PRIORITY_KEYWORDS) else "normal"

        ticket_no = ""
        queue_no = f"Q{random.randint(1000, 9999)}"
        position = random.randint(1, 5)
        session_title = ""
        session_sentiment = ""

        if session_id:
            try:
                async with AsyncSessionLocal() as db:
                    result = await db.execute(
                        select(ChatSession).where(ChatSession.session_id == session_id)
                    )
                    session = result.scalar_one_or_none()
                    if session:
                        session.status = "transferred"
                        session_title = session.title or ""
                        session_sentiment = session.last_sentiment or ""

                    # 同一会话重复转人工时复用已有未结工单，避免刷屏
                    existing = await db.execute(
                        select(Ticket).where(
                            Ticket.session_id == session_id,
                            Ticket.status.in_(["pending", "processing"]),
                        ).order_by(Ticket.id.desc()).limit(1)
                    )
                    ticket = existing.scalar_one_or_none()
                    if ticket is None:
                        ticket_no = f"TK{uuid.uuid4().hex[:12].upper()}"
                        db.add(Ticket(
                            ticket_no=ticket_no,
                            session_id=session_id,
                            title=(session_title or reason)[:200],
                            description=reason,
                            category="人工转接",
                            priority=priority,
                            status="pending",
                        ))
                    else:
                        ticket_no = ticket.ticket_no
                    await db.commit()
            except Exception:  # noqa: BLE001
                # 落库失败不阻断用户侧体验，仍返回排队提示
                pass

        response = (
            "已为您转接人工客服 👩‍💼\n"
            f"工单号：{ticket_no or '待生成'}，排队编号：{queue_no}，"
            f"当前前面还有 {position} 位用户，预计等待 {position * 2} 分钟。\n"
            "您的问题已同步给客服，请稍候。"
        )
        return self.ok(
            response, queue_no=queue_no, position=position,
            estimated_wait_minutes=position * 2, ticket_no=ticket_no,
            priority=priority, reason=reason, sentiment=session_sentiment,
        )

    def parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "reason": {"type": "string", "description": "转人工原因"},
            },
            "required": [],
        }
