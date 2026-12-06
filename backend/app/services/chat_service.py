"""对话服务：会话生命周期 + 消息持久化 + Agent 调度。"""
import json
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional

from sqlalchemy import select

from app.agents.customer_agent import CustomerServiceAgent
from app.core.database import AsyncSessionLocal
from app.models import ChatSession, IntentRecord, Message, Ticket
from app.utils.logger import logger


class ChatService:
    """管理对话会话。Agent 实例按 session 缓存在进程内。"""

    _agent_cache: Dict[str, CustomerServiceAgent] = {}

    @classmethod
    def new_session_id(cls) -> str:
        return f"sess_{uuid.uuid4().hex[:16]}"

    async def create_session(self, user_id: Optional[int] = None) -> str:
        session_id = self.new_session_id()
        async with AsyncSessionLocal() as db:
            db.add(ChatSession(
                session_id=session_id, user_id=user_id, status="active",
                title="新对话",
            ))
            await db.commit()
        logger.info(f"创建会话: {session_id}")
        return session_id

    async def ensure_session(
        self, session_id: Optional[str], user_id: Optional[int]
    ) -> str:
        if not session_id:
            return await self.create_session(user_id)
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(ChatSession).where(ChatSession.session_id == session_id)
            )
            if result.scalar_one_or_none() is None:
                db.add(ChatSession(
                    session_id=session_id, user_id=user_id, status="active",
                    title="新对话",
                ))
                await db.commit()
        return session_id

    def _get_agent(self, session_id: str, user_id: Optional[int]) -> CustomerServiceAgent:
        key = f"{session_id}:{user_id}"
        if key not in self._agent_cache:
            self._agent_cache[key] = CustomerServiceAgent(session_id, user_id)
            # 简单 LRU：超过 200 个会话清理最早的一半
            if len(self._agent_cache) > 200:
                for k in list(self._agent_cache.keys())[:100]:
                    del self._agent_cache[k]
        return self._agent_cache[key]

    async def chat(
        self, message: str, session_id: str, user_id: Optional[int] = None
    ) -> Dict[str, Any]:
        # 人工接管期间小e 完全静默：只把用户消息落库（坐席后台实时可见），
        # 不生成任何机器人回复，避免与坐席抢答、反复刷屏。
        # 工单关闭后会话恢复 active，小e 自动重新接管。
        async with AsyncSessionLocal() as db:
            session = (
                await db.execute(
                    select(ChatSession).where(
                        ChatSession.session_id == session_id
                    )
                )
            ).scalar_one_or_none()
            if session and session.status == "transferred":
                await self._persist_user_only(session_id, message)
                return {
                    "session_id": session_id,
                    "response": "",
                    "intent": {
                        "intent_code": "human_agent",
                        "intent_name": "人工服务中",
                        "confidence": 1.0,
                    },
                    "sentiment": "neutral",
                    "sentiment_score": 0.0,
                    "suggested_actions": [],
                    "extra": {"awaiting_human": True, "silent": True},
                }

        agent = self._get_agent(session_id, user_id)
        result = await agent.chat(message)

        await self._persist(session_id, user_id, message, result)
        return {"session_id": session_id, **result}

    async def _persist_user_only(self, session_id: str, user_message: str) -> None:
        """人工接管期间只落库用户消息，不写任何机器人回复。"""
        try:
            async with AsyncSessionLocal() as db:
                db.add(Message(
                    session_id=session_id,
                    role="user",
                    content=user_message,
                ))
                session_result = await db.execute(
                    select(ChatSession).where(ChatSession.session_id == session_id)
                )
                session = session_result.scalar_one_or_none()
                if session:
                    session.last_intent = "human_agent"
                    session.updated_at = datetime.utcnow()
                await db.commit()
        except Exception as exc:  # noqa: BLE001
            logger.error(f"用户消息持久化失败: {exc}")

    async def _persist(
        self, session_id: str, user_id: Optional[int],
        user_message: str, result: Dict[str, Any],
    ) -> None:
        try:
            async with AsyncSessionLocal() as db:
                intent = result.get("intent", {})
                sentiment = result.get("sentiment", "neutral")

                db.add(Message(
                    session_id=session_id,
                    role="user",
                    content=user_message,
                    intent_code=intent.get("intent_code"),
                    sentiment=sentiment,
                ))
                db.add(Message(
                    session_id=session_id,
                    role="assistant",
                    content=result.get("response", ""),
                    intent_code=intent.get("intent_code"),
                    sentiment=sentiment,
                    sentiment_score=str(result.get("sentiment_score", 0.0)),
                    tool_calls=json.dumps(
                        result.get("extra", {}).get("tool_calls", []),
                        ensure_ascii=False,
                    ),
                ))
                db.add(IntentRecord(
                    session_id=session_id,
                    user_id=user_id,
                    user_text=user_message[:500],
                    intent_code=intent.get("intent_code", "fallback"),
                    confidence=intent.get("confidence", 0.0),
                    handler_type=intent.get("handler_type"),
                    sentiment=sentiment,
                ))

                session_result = await db.execute(
                    select(ChatSession).where(ChatSession.session_id == session_id)
                )
                session = session_result.scalar_one_or_none()
                if session:
                    session.last_intent = intent.get("intent_code")
                    session.last_sentiment = sentiment
                    if session.title == "新对话" and len(user_message) > 0:
                        session.title = user_message[:30]
                    session.updated_at = datetime.utcnow()
                await db.commit()
        except Exception as exc:  # noqa: BLE001
            logger.error(f"消息持久化失败: {exc}")

    async def get_history(self, session_id: str, limit: int = 50) -> List[Dict[str, Any]]:
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Message)
                .where(Message.session_id == session_id)
                .order_by(Message.created_at.asc())
                .limit(limit)
            )
            messages = result.scalars().all()
            return [
                {
                    "role": m.role,
                    "content": m.content,
                    "intent_code": m.intent_code,
                    "sentiment": m.sentiment,
                    "created_at": m.created_at.isoformat() if m.created_at else None,
                }
                for m in messages
            ]

    async def list_sessions(self, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        async with AsyncSessionLocal() as db:
            stmt = select(ChatSession).order_by(ChatSession.updated_at.desc()).limit(50)
            if user_id:
                stmt = stmt.where(ChatSession.user_id == user_id)
            result = await db.execute(stmt)
            return [
                {
                    "session_id": s.session_id,
                    "title": s.title,
                    "status": s.status,
                    "last_intent": s.last_intent,
                    "updated_at": s.updated_at.isoformat() if s.updated_at else None,
                }
                for s in result.scalars().all()
            ]
