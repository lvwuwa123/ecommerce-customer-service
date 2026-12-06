"""意图识别记录模型（用于数据分析看板）。"""
from sqlalchemy import Column, DateTime, Float, Integer, String, Text
from sqlalchemy.sql import func

from app.core.database import Base


class IntentRecord(Base):
    __tablename__ = "intent_records"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    session_id = Column(String(64), index=True, nullable=True)
    user_id = Column(Integer, index=True, nullable=True)
    user_text = Column(Text, nullable=True)
    intent_code = Column(String(64), index=True, nullable=False)
    confidence = Column(Float, default=0.0)
    handler_type = Column(String(32), nullable=True)
    sentiment = Column(String(32), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
