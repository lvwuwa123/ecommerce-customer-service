"""数据分析 API（数据看板）。

整个路由组强制后台鉴权：运营数据不对匿名访客开放。
"""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select

from app.api.deps import require_staff
from app.core.database import AsyncSessionLocal
from app.models import ChatSession, IntentRecord, Message, Ticket

router = APIRouter(dependencies=[Depends(require_staff)])


@router.get("/overview", summary="运营概览")
async def overview():
    async with AsyncSessionLocal() as db:
        total_sessions = (await db.execute(
            select(func.count(ChatSession.id))
        )).scalar() or 0
        total_messages = (await db.execute(
            select(func.count(Message.id))
        )).scalar() or 0
        transferred = (await db.execute(
            select(func.count(ChatSession.id)).where(
                ChatSession.status == "transferred"
            )
        )).scalar() or 0
        negative = (await db.execute(
            select(func.count(IntentRecord.id)).where(
                IntentRecord.sentiment == "negative"
            )
        )).scalar() or 0
        open_tickets = (await db.execute(
            select(func.count(Ticket.id)).where(
                Ticket.status.in_(["pending", "processing"])
            )
        )).scalar() or 0

    return {
        "total_sessions": total_sessions,
        "total_messages": total_messages,
        "transferred_sessions": transferred,
        "transfer_rate": round(transferred / total_sessions, 4) if total_sessions else 0,
        "negative_messages": negative,
        "open_tickets": open_tickets,
    }


@router.get("/intent-distribution", summary="意图分布")
async def intent_distribution():
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(IntentRecord.intent_code, func.count(IntentRecord.id))
            .group_by(IntentRecord.intent_code)
            .order_by(func.count(IntentRecord.id).desc())
        )
        rows = result.all()
    return [
        {"intent_code": code, "count": count}
        for code, count in rows
    ]


@router.get("/sentiment-distribution", summary="情感分布")
async def sentiment_distribution():
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(IntentRecord.sentiment, func.count(IntentRecord.id))
            .group_by(IntentRecord.sentiment)
        )
        rows = result.all()
    return [{"sentiment": s or "unknown", "count": c} for s, c in rows]


@router.get("/daily-trend", summary="每日趋势")
async def daily_trend(days: int = 7):
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(
                func.date(IntentRecord.created_at).label("day"),
                func.count(IntentRecord.id).label("count"),
            )
            .group_by(func.date(IntentRecord.created_at))
            .order_by(func.date(IntentRecord.created_at).desc())
            .limit(days)
        )
        rows = result.all()
    return [{"date": str(day), "count": count} for day, count in reversed(rows)]
