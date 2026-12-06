"""意图识别相关 schemas。"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class Entity(BaseModel):
    type: str
    value: str
    start: int = 0
    end: int = 0


class IntentResult(BaseModel):
    intent_code: str
    intent_name: str = ""
    confidence: float = 0.0
    entities: List[Entity] = Field(default_factory=list)
    handler_type: str = "llm"
    priority: int = 0


class IntentRecognizeRequest(BaseModel):
    text: str
    user_id: Optional[int] = None


class IntentRecognizeResponse(BaseModel):
    intent: IntentResult
    extra: Dict[str, Any] = Field(default_factory=dict)
