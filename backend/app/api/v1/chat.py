"""对话 API。"""
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from app.api.deps import get_current_user_id
from app.schemas.chat import ChatRequest, ChatResponse, HistoryResponse, SessionCreateResponse
from app.services.chat_service import ChatService

router = APIRouter()
chat_service = ChatService()


class SessionRequest(BaseModel):
    user_id: int | None = None


@router.post("/session", response_model=SessionCreateResponse, summary="创建会话")
async def create_session(
    req: SessionRequest = SessionRequest(),
    user_id: int | None = Depends(get_current_user_id),
):
    sid = await chat_service.create_session(user_id or req.user_id)
    return SessionCreateResponse(session_id=sid)


@router.get("/sessions", summary="会话列表")
async def list_sessions(user_id: int | None = Depends(get_current_user_id)):
    sessions = await chat_service.list_sessions(user_id)
    return {"sessions": sessions, "total": len(sessions)}


@router.get("/history/{session_id}", response_model=HistoryResponse, summary="会话历史")
async def get_history(session_id: str):
    messages = await chat_service.get_history(session_id)
    return HistoryResponse(session_id=session_id, messages=messages)


@router.post("", response_model=ChatResponse, summary="发送消息")
async def chat(
    req: ChatRequest,
    user_id: int | None = Depends(get_current_user_id),
):
    session_id = await chat_service.ensure_session(req.session_id, user_id or req.user_id)
    result = await chat_service.chat(req.message, session_id, user_id or req.user_id)
    return ChatResponse(
        response=result.get("response", ""),
        session_id=session_id,
        intent=result.get("intent"),
        sentiment=result.get("sentiment", "neutral"),
        sentiment_score=result.get("sentiment_score", 0.0),
        suggested_actions=result.get("suggested_actions", []),
        extra=result.get("extra", {}),
    )


@router.websocket("/ws/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str):
    """WebSocket 实时对话。"""
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_json()
            message = data.get("message", "")
            if not message:
                await websocket.send_json({"error": "empty message"})
                continue
            result = await chat_service.chat(message, session_id)
            await websocket.send_json(result)
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # noqa: BLE001
        await websocket.send_json({"error": str(exc)})
