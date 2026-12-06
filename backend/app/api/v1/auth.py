"""后台认证 API：登录、当前用户、登出。"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import require_staff
from app.core.database import AsyncSessionLocal
from app.core.security import create_access_token, verify_password
from app.models import User
from app.utils.logger import logger

router = APIRouter()


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=64)
    password: str = Field(..., min_length=1, max_length=128)


def _user_dict(u: User) -> dict:
    return {
        "id": u.id,
        "username": u.username,
        "nickname": u.nickname,
        "email": u.email,
        "is_superuser": bool(u.is_superuser),
    }


@router.post("/login", summary="后台登录")
async def login(req: LoginRequest):
    """校验账号密码，返回 JWT。仅具备后台权限的账号可登录。"""
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(
                select(User).where(User.username == req.username)
            )
        ).scalar_one_or_none()

    # 用户不存在与密码错误返回同一提示，避免暴露账号是否存在
    if user is None or not user.hashed_password:
        logger.warning(f"后台登录失败：账号不存在 {req.username}")
        raise HTTPException(status_code=401, detail="账号或密码错误")
    if not verify_password(req.password, user.hashed_password):
        logger.warning(f"后台登录失败：密码错误 {req.username}")
        raise HTTPException(status_code=401, detail="账号或密码错误")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="账号已被停用")
    if not user.is_superuser:
        logger.warning(f"后台登录失败：无后台权限 {req.username}")
        raise HTTPException(status_code=403, detail="当前账号无后台访问权限")

    token = create_access_token(
        {"user_id": user.id, "username": user.username, "scope": "staff"}
    )
    logger.info(f"后台登录成功：{user.username}")
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": _user_dict(user),
    }


@router.get("/me", summary="当前登录用户")
async def me(user: User = Depends(require_staff)):
    """用于前端校验本地 token 是否仍然有效。"""
    return {"user": _user_dict(user)}
