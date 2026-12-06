"""工单模型。"""
from sqlalchemy import Column, DateTime, Enum, Integer, String, Text
from sqlalchemy.sql import func

from app.core.database import Base


class Ticket(Base):
    __tablename__ = "tickets"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    ticket_no = Column(String(64), unique=True, index=True, nullable=False)
    session_id = Column(String(64), index=True, nullable=True)
    user_id = Column(Integer, index=True, nullable=True)
    title = Column(String(200), nullable=True)
    description = Column(Text, nullable=True)
    category = Column(String(64), nullable=True)
    priority = Column(String(16), default="normal")
    status = Column(
        Enum("pending", "processing", "resolved", "closed", name="ticket_status"),
        default="pending",
    )
    assignee = Column(String(64), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
