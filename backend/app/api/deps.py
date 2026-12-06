"""API 依赖注入。"""
from typing import Optional

from fastapi import Depends, Header, HTTPException
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.security import decode_access_token
from app.models import User


def _extract_token(authorization: Optional[str]) -> Optional[str]:
    """从 Authorization 头取出 Bearer token，格式非法时抛 401。"""
    if not authorization:
        return None
    if not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Invalid authorization header")
    return authorization.split(" ", 1)[1].strip() or None


async def get_current_user_id(
    authorization: Optional[str] = Header(None),
) -> Optional[int]:
    """可选认证：无 token 时允许匿名访问（演示模式），有 token 时校验。"""
    token = _extract_token(authorization)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(status_code=401, detail="Invalid or expired token")
    return payload.get("user_id")


async def require_staff(
    authorization: Optional[str] = Header(None),
) -> User:
    """后台鉴权：必须是已登录且具备后台权限（is_superuser）的用户。

    用于坐席工作台与数据看板的所有接口。无 token / token 无效 / 无权限一律拒绝，
    不再提供匿名降级，避免后台数据被公开访问。
    """
    token = _extract_token(authorization)
    if not token:
        raise HTTPException(
            status_code=401,
            detail="需要登录后台账号",
            headers={"WWW-Authenticate": "Bearer"},
        )
    payload = decode_access_token(token)
    if not payload:
        raise HTTPException(
            status_code=401,
            detail="登录已过期，请重新登录",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user_id = payload.get("user_id")
    if not user_id:
        raise HTTPException(status_code=401, detail="无效的登录凭据")

    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()

    # 每次请求都回查数据库：账号被停用或删除后，旧 token 立即失效
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="账号不存在或已被停用")
    if not user.is_superuser:
        raise HTTPException(status_code=403, detail="当前账号无后台访问权限")
    return user
