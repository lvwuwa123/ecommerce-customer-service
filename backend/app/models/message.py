"""消息模型。"""
from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from app.core.database import Base


class Message(Base):
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(String(64), index=True, nullable=False)
    role = Column(String(16), nullable=False)  # user / assistant / system
    content = Column(Text, nullable=False)
    intent_code = Column(String(64), nullable=True)
    sentiment = Column(String(32), nullable=True)
    sentiment_score = Column(String(16), nullable=True)
    tool_calls = Column(Text, nullable=True)  # JSON
    created_at = Column(DateTime, server_default=func.now())
