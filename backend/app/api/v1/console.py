"""人工坐席后台 API：工单队列、会话记录、接单与关单。

整个路由组强制后台鉴权：router 级依赖保证新增接口不会漏掉校验。
"""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import func, select

from app.api.deps import require_staff
from app.core.database import AsyncSessionLocal
from app.models import ChatSession, Message, Ticket

router = APIRouter(dependencies=[Depends(require_staff)])


class TicketUpdateRequest(BaseModel):
    status: Optional[str] = None
    assignee: Optional[str] = None
    priority: Optional[str] = None


class ReplyRequest(BaseModel):
    content: str
    assignee: Optional[str] = None


def _ticket_dict(t: Ticket) -> Dict[str, Any]:
    return {
        "id": t.id,
        "ticket_no": t.ticket_no,
        "session_id": t.session_id,
        "title": t.title,
        "description": t.description,
        "category": t.category,
        "priority": t.priority,
        "status": t.status,
        "assignee": t.assignee,
        "created_at": str(t.created_at) if t.created_at else None,
        "updated_at": str(t.updated_at) if t.updated_at else None,
    }


@router.get("/tickets", summary="工单列表")
async def list_tickets(
    status: Optional[str] = None,
    priority: Optional[str] = None,
    limit: int = Query(default=50, le=200),
):
    async with AsyncSessionLocal() as db:
        stmt = select(Ticket)
        if status:
            stmt = stmt.where(Ticket.status == status)
        if priority:
            stmt = stmt.where(Ticket.priority == priority)
        # 高优先级优先，其次按创建时间倒序
        stmt = stmt.order_by(
            Ticket.priority.desc(), Ticket.created_at.desc()
        ).limit(limit)
        rows = (await db.execute(stmt)).scalars().all()
        return {"tickets": [_ticket_dict(t) for t in rows], "total": len(rows)}


@router.get("/tickets/{ticket_no}", summary="工单详情（含会话记录）")
async def get_ticket(ticket_no: str):
    async with AsyncSessionLocal() as db:
        ticket = (
            await db.execute(select(Ticket).where(Ticket.ticket_no == ticket_no))
        ).scalar_one_or_none()
        if ticket is None:
            raise HTTPException(status_code=404, detail="工单不存在")

        messages: List[Dict[str, Any]] = []
        session_info: Dict[str, Any] = {}
        if ticket.session_id:
            session = (
                await db.execute(
                    select(ChatSession).where(
                        ChatSession.session_id == ticket.session_id
                    )
                )
            ).scalar_one_or_none()
            if session:
                session_info = {
                    "session_id": session.session_id,
                    "status": session.status,
                    "title": session.title,
                    "last_intent": session.last_intent,
                    "last_sentiment": session.last_sentiment,
                    "created_at": str(session.created_at) if session.created_at else None,
                }
            rows = (
                await db.execute(
                    select(Message)
                    .where(Message.session_id == ticket.session_id)
                    .order_by(Message.id.asc())
                )
            ).scalars().all()
            messages = [
                {
                    "role": m.role,
                    "content": m.content,
                    "intent_code": m.intent_code,
                    "sentiment": m.sentiment,
                    "created_at": str(m.created_at) if m.created_at else None,
                }
                for m in rows
            ]
        # 处理结论 = 坐席最后一条回复，便于坐席快速确认闭环结果
        resolution = next(
            (m["content"] for m in reversed(messages) if m["role"] == "agent"), ""
        )
        return {
            **_ticket_dict(ticket),
            "session": session_info,
            "messages": messages,
            "resolution": resolution,
            "has_agent_reply": bool(resolution),
        }


@router.post("/tickets/{ticket_no}/reply", summary="坐席回复用户（写入会话）")
async def reply_ticket(ticket_no: str, req: ReplyRequest):
    """坐席回复直接写入关联会话，用户在对话页可实时看到。"""
    content = (req.content or "").strip()
    if not content:
        raise HTTPException(status_code=400, detail="回复内容不能为空")

    async with AsyncSessionLocal() as db:
        ticket = (
            await db.execute(select(Ticket).where(Ticket.ticket_no == ticket_no))
        ).scalar_one_or_none()
        if ticket is None:
            raise HTTPException(status_code=404, detail="工单不存在")
        if ticket.status == "closed":
            raise HTTPException(status_code=400, detail="已关闭工单不能回复")
        if not ticket.session_id:
            raise HTTPException(status_code=400, detail="工单未关联会话，无法回复用户")

        # 首次回复自动接单，避免工单卡在 pending 无人认领
        if ticket.status == "pending":
            ticket.status = "processing"
        if req.assignee:
            ticket.assignee = req.assignee
        elif not ticket.assignee:
            ticket.assignee = "人工坐席"

        msg = Message(
            session_id=ticket.session_id,
            role="agent",
            content=content,
        )
        db.add(msg)
        # commit 后 ORM 属性会过期，再读会触发异步懒加载；此处先做快照
        # 注意不要在此处 flush：onupdate=func.now() 会让 updated_at 过期，
        # 快照读它同样会触发 MissingGreenlet
        snapshot = _ticket_dict(ticket)
        await db.commit()
        return {
            "success": True,
            **snapshot,
            "content": content,
        }


@router.post("/tickets/{ticket_no}/claim", summary="坐席接单")
async def claim_ticket(ticket_no: str, assignee: str = Query(..., min_length=1)):
    async with AsyncSessionLocal() as db:
        ticket = (
            await db.execute(select(Ticket).where(Ticket.ticket_no == ticket_no))
        ).scalar_one_or_none()
        if ticket is None:
            raise HTTPException(status_code=404, detail="工单不存在")
        if ticket.status in ("resolved", "closed"):
            raise HTTPException(status_code=400, detail="已结工单不能接单")
        ticket.status = "processing"
        ticket.assignee = assignee
        # commit 后 ORM 属性会过期，再读会触发异步懒加载；此处先做快照
        snapshot = _ticket_dict(ticket)
        await db.commit()
        return {"success": True, **snapshot}


@router.patch("/tickets/{ticket_no}", summary="更新工单状态/优先级")
async def update_ticket(ticket_no: str, req: TicketUpdateRequest):
    valid_status = {"pending", "processing", "resolved", "closed"}
    valid_priority = {"low", "normal", "high", "urgent"}
    if req.status and req.status not in valid_status:
        raise HTTPException(status_code=400, detail=f"status 必须是 {valid_status}")
    if req.priority and req.priority not in valid_priority:
        raise HTTPException(status_code=400, detail=f"priority 必须是 {valid_priority}")

    async with AsyncSessionLocal() as db:
        ticket = (
            await db.execute(select(Ticket).where(Ticket.ticket_no == ticket_no))
        ).scalar_one_or_none()
        if ticket is None:
            raise HTTPException(status_code=404, detail="工单不存在")

        closing = req.status == "closed" and ticket.status != "closed"
        if closing:
            # 真闭环：没有坐席回复不允许关单，避免"未处理就结束"
            replied = (
                await db.execute(
                    select(Message.id).where(
                        Message.session_id == ticket.session_id,
                        Message.role == "agent",
                    ).limit(1)
                )
            ).scalar_one_or_none()
            if replied is None:
                raise HTTPException(
                    status_code=400, detail="请先回复用户后再关闭工单"
                )

            # 关单通知写入会话，并把对话交回机器人
            if ticket.session_id:
                db.add(Message(
                    session_id=ticket.session_id,
                    role="system",
                    content=(
                        f"人工坐席已完成处理，工单 {ticket_no} 已关闭。"
                        "如有新问题，小e 继续为您服务。"
                    ),
                ))
                session = (
                    await db.execute(
                        select(ChatSession).where(
                            ChatSession.session_id == ticket.session_id
                        )
                    )
                ).scalar_one_or_none()
                if session and session.status == "transferred":
                    session.status = "active"

        if req.status:
            ticket.status = req.status
        if req.assignee is not None:
            ticket.assignee = req.assignee
        if req.priority:
            ticket.priority = req.priority
        # commit 后 ORM 属性会过期，再读会触发异步懒加载；此处先做快照
        snapshot = _ticket_dict(ticket)
        await db.commit()
        return {"success": True, **snapshot}


@router.get("/stats", summary="坐席工作台统计")
async def console_stats():
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(Ticket.status, func.count(Ticket.id)).group_by(Ticket.status)
        )
        counts = {row[0]: row[1] for row in result.all()}
        return {
            "pending": counts.get("pending", 0),
            "processing": counts.get("processing", 0),
            "resolved": counts.get("resolved", 0),
            "closed": counts.get("closed", 0),
            "total": sum(counts.values()),
        }
