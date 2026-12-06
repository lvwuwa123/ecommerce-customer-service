"""API 依赖注入。"""
from typing import Optional

from fastapi import Header, HTTPException

from app.core.config import settings
from app.core.security import decode_access_token


async def get_current_user_id(
    authorization: Optional[str] = Header(None),
) -> Optional[int]:
    """可选认证：无 token 时允许匿名访问（演示模式），有 token 时校验。"""
    if not authorization:
        return None
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid authorization header")
    token = authorization.split(" ", 1)[1]
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return payload.get("user_id")
