"""对话相关 schemas。"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field

from app.schemas.intent import IntentResult


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: Optional[str] = None
    user_id: Optional[int] = None
    stream: bool = False


class ChatResponse(BaseModel):
    response: str
    session_id: str
    intent: Optional[IntentResult] = None
    sentiment: str = "neutral"
    sentiment_score: float = 0.0
    suggested_actions: List[str] = Field(default_factory=list)
    extra: Dict[str, Any] = Field(default_factory=dict)


class MessageItem(BaseModel):
    role: str
    content: str
    created_at: Optional[str] = None
    intent_code: Optional[str] = None
    sentiment: Optional[str] = None


class SessionCreateResponse(BaseModel):
    session_id: str
    created_at: Optional[str] = None


class HistoryResponse(BaseModel):
    session_id: str
    messages: List[MessageItem]
