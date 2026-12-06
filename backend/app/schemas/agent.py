"""Agent 相关 schemas。"""
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class ToolCallRequest(BaseModel):
    tool_name: str
    parameters: Dict[str, Any] = Field(default_factory=dict)


class ToolCallResponse(BaseModel):
    success: bool
    response: str
    data: Dict[str, Any] = Field(default_factory=dict)


class AgentChatRequest(BaseModel):
    message: str
    session_id: Optional[str] = None
    user_id: Optional[int] = None


class ToolDefinition(BaseModel):
    name: str
    description: str
    parameters: Dict[str, Any] = Field(default_factory=dict)


class AgentInfoResponse(BaseModel):
    name: str
    personality: str
    tools: List[ToolDefinition] = Field(default_factory=list)
    max_iterations: int = 5
