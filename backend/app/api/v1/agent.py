"""Agent API。"""
from fastapi import APIRouter

from app.agents.customer_agent import CustomerServiceAgent
from app.schemas.agent import (
    AgentChatRequest, AgentInfoResponse, ToolCallRequest, ToolCallResponse,
    ToolDefinition,
)
from app.schemas.chat import ChatResponse

router = APIRouter()


@router.get("/info", response_model=AgentInfoResponse, summary="Agent 信息")
async def agent_info():
    agent = CustomerServiceAgent("info")
    info = agent.get_info()
    # get_info 返回 OpenAI Function Calling 格式，转换为扁平的 ToolDefinition
    tools = []
    for t in info["tools"]:
        func = t.get("function", t)
        tools.append(ToolDefinition(
            name=func.get("name", ""),
            description=func.get("description", ""),
            parameters=func.get("parameters", {}),
        ))
    return AgentInfoResponse(
        name=info["name"],
        personality=info["personality"],
        tools=tools,
        max_iterations=info["max_iterations"],
    )


@router.post("/chat", response_model=ChatResponse, summary="Agent 对话")
async def agent_chat(req: AgentChatRequest):
    sid = req.session_id or "agent-default"
    agent = CustomerServiceAgent(sid, req.user_id)
    result = await agent.chat(req.message)
    return ChatResponse(
        response=result["response"],
        session_id=sid,
        intent=result["intent"],
        sentiment=result["sentiment"],
        sentiment_score=result["sentiment_score"],
        suggested_actions=result.get("suggested_actions", []),
        extra=result.get("extra", {}),
    )


@router.post("/tool", response_model=ToolCallResponse, summary="直接调用工具")
async def call_tool(req: ToolCallRequest):
    agent = CustomerServiceAgent("tool-test")
    result = await agent.run_tool(req.tool_name, req.parameters)
    return ToolCallResponse(
        success=result.get("success", False),
        response=result.get("response", ""),
        data=result.get("data", {}),
    )
