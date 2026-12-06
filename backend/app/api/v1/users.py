"""后台用户管理 API（增查改 + 停用，不提供删除）。

整个路由组强制后台鉴权：router 级依赖保证新增接口不会漏掉校验。

设计原则：
- 账号只增不删：离职/废弃账号一律停用（is_active=False），历史会话、工单、
  消息记录全部保留，避免删号导致历史数据悬空或丢失。
- 任何响应都不返回 hashed_password。
- username 创建后不可修改（避免破坏登录凭据与历史关联）。
- 不能停用或取消「当前登录的自己」的后台权限，避免把自己锁在门外。
- 不能把最后一个启用中的后台账号停用或取消后台权限，避免后台彻底无人可登录。
"""
import re
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, or_, select

from app.api.deps import require_staff
from app.core.database import AsyncSessionLocal
from app.core.security import get_password_hash
from app.models import User
from app.utils.logger import logger

router = APIRouter(dependencies=[Depends(require_staff)])

USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_.\-]{3,32}$")
MIN_PASSWORD_LEN = 8


class UserCreateRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=32)
    password: str = Field(..., min_length=MIN_PASSWORD_LEN, max_length=128)
    nickname: Optional[str] = Field(default=None, max_length=64)
    email: Optional[str] = Field(default=None, max_length=128)
    is_active: bool = True
    is_superuser: bool = False

    @field_validator("username")
    @classmethod
    def _check_username(cls, v: str) -> str:
        v = v.strip()
        if not USERNAME_PATTERN.match(v):
            raise ValueError("用户名只能包含字母、数字、下划线、点和中划线，长度 3-32 位")
        return v

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: Optional[str]) -> Optional[str]:
        v = (v or "").strip()
        if not v:
            return None
        if "@" not in v or v.startswith("@") or v.endswith("@"):
            raise ValueError("邮箱格式不正确")
        return v


class UserUpdateRequest(BaseModel):
    """部分更新：未传的字段保持不变。username 不在可改字段内。"""

    password: Optional[str] = Field(default=None, min_length=MIN_PASSWORD_LEN, max_length=128)
    nickname: Optional[str] = Field(default=None, max_length=64)
    email: Optional[str] = Field(default=None, max_length=128)
    is_active: Optional[bool] = None
    is_superuser: Optional[bool] = None

    @field_validator("email")
    @classmethod
    def _check_email(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        v = v.strip()
        if not v:
            return None
        if "@" not in v or v.startswith("@") or v.endswith("@"):
            raise ValueError("邮箱格式不正确")
        return v


def _user_dict(u: User) -> Dict[str, Any]:
    """对外的用户结构：不含密码哈希。"""
    return {
        "id": u.id,
        "username": u.username,
        "nickname": u.nickname,
        "email": u.email,
        "is_active": bool(u.is_active),
        "is_superuser": bool(u.is_superuser),
        "created_at": str(u.created_at) if u.created_at else None,
        "updated_at": str(u.updated_at) if u.updated_at else None,
    }


async def _count_active_staff(db, exclude_id: Optional[int] = None) -> int:
    """统计启用中的后台账号数量（可排除某个账号）。"""
    stmt = select(func.count(User.id)).where(
        User.is_superuser.is_(True), User.is_active.is_(True)
    )
    if exclude_id is not None:
        stmt = stmt.where(User.id != exclude_id)
    return int((await db.execute(stmt)).scalar_one())


@router.get("", summary="用户列表")
async def list_users(
    keyword: Optional[str] = Query(default=None, description="按用户名/昵称/邮箱模糊搜索"),
    role: Optional[str] = Query(default=None, description="staff=后台账号，user=普通用户"),
    is_active: Optional[bool] = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
):
    async with AsyncSessionLocal() as db:
        stmt = select(User)
        count_stmt = select(func.count(User.id))

        conditions = []
        kw = (keyword or "").strip()
        if kw:
            like = f"%{kw}%"
            conditions.append(
                or_(
                    User.username.like(like),
                    User.nickname.like(like),
                    User.email.like(like),
                )
            )
        if role == "staff":
            conditions.append(User.is_superuser.is_(True))
        elif role == "user":
            conditions.append(User.is_superuser.is_(False))
        if is_active is not None:
            conditions.append(User.is_active.is_(is_active))

        for c in conditions:
            stmt = stmt.where(c)
            count_stmt = count_stmt.where(c)

        total = int((await db.execute(count_stmt)).scalar_one())
        rows = (
            await db.execute(stmt.order_by(User.id.asc()).limit(limit).offset(offset))
        ).scalars().all()
        return {
            "users": [_user_dict(u) for u in rows],
            "total": total,
            "limit": limit,
            "offset": offset,
        }


@router.get("/{user_id}", summary="用户详情")
async def get_user(user_id: int):
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=404, detail="用户不存在")
        return {"user": _user_dict(user)}


@router.post("", summary="创建用户", status_code=201)
async def create_user(req: UserCreateRequest):
    async with AsyncSessionLocal() as db:
        dup = (
            await db.execute(select(User).where(User.username == req.username))
        ).scalar_one_or_none()
        if dup is not None:
            raise HTTPException(status_code=409, detail="用户名已存在")
        if req.email:
            dup_email = (
                await db.execute(select(User).where(User.email == req.email))
            ).scalar_one_or_none()
            if dup_email is not None:
                raise HTTPException(status_code=409, detail="邮箱已被使用")

        user = User(
            username=req.username,
            email=req.email,
            nickname=(req.nickname or "").strip() or None,
            hashed_password=get_password_hash(req.password),
            is_active=req.is_active,
            is_superuser=req.is_superuser,
        )
        db.add(user)
        await db.commit()
        # commit 后属性会过期，必须用 refresh 显式异步加载，直接读会触发 MissingGreenlet
        await db.refresh(user)
        snapshot = _user_dict(user)
        logger.info(f"后台创建用户：{req.username}（后台权限={req.is_superuser}）")
        return {"success": True, "user": snapshot}


@router.put("/{user_id}", summary="更新用户（部分字段）")
async def update_user(
    user_id: int,
    req: UserUpdateRequest,
    current: User = Depends(require_staff),
):
    async with AsyncSessionLocal() as db:
        user = (
            await db.execute(select(User).where(User.id == user_id))
        ).scalar_one_or_none()
        if user is None:
            raise HTTPException(status_code=404, detail="用户不存在")

        is_self = user.id == current.id
        fields = req.model_dump(exclude_unset=True)

        # 不允许把自己停用或取消后台权限，否则当前会话立刻失去后台访问能力
        if is_self:
            if fields.get("is_active") is False:
                raise HTTPException(status_code=400, detail="不能停用当前登录的账号")
            if fields.get("is_superuser") is False:
                raise HTTPException(status_code=400, detail="不能取消当前登录账号的后台权限")

        # 保护最后一个启用中的后台账号，避免后台无人可登录
        losing_staff = fields.get("is_active") is False or fields.get("is_superuser") is False
        if losing_staff and user.is_superuser and user.is_active:
            remaining = await _count_active_staff(db, exclude_id=user.id)
            if remaining == 0:
                raise HTTPException(
                    status_code=400,
                    detail="系统至少需要保留一个启用中的后台账号",
                )

        if "email" in fields and fields["email"]:
            dup_email = (
                await db.execute(
                    select(User).where(User.email == fields["email"], User.id != user_id)
                )
            ).scalar_one_or_none()
            if dup_email is not None:
                raise HTTPException(status_code=409, detail="邮箱已被使用")

        if "password" in fields and fields["password"]:
            user.hashed_password = get_password_hash(fields["password"])
            logger.info(f"后台重置用户密码：{user.username}")
        if "nickname" in fields:
            user.nickname = (fields["nickname"] or "").strip() or None
        if "email" in fields:
            user.email = fields["email"] or None
        if "is_active" in fields and fields["is_active"] is not None:
            user.is_active = fields["is_active"]
        if "is_superuser" in fields and fields["is_superuser"] is not None:
            user.is_superuser = fields["is_superuser"]

        snapshot = _user_dict(user)
        await db.commit()
        # 重新加载以拿到数据库侧更新的 updated_at（直接读过期属性会触发 MissingGreenlet）
        await db.refresh(user)
        snapshot["updated_at"] = str(user.updated_at) if user.updated_at else None
        logger.info(f"后台更新用户：{user.username}（{', '.join(fields.keys()) or '无变更'}）")
        return {"success": True, "user": snapshot}


@router.delete("/{user_id}", summary="不支持删除（请改用停用）", status_code=405)
async def delete_user_forbidden(user_id: int):
    """账号不支持物理删除：历史会话与工单需要保留。

    保留该路径只是为了让误调用方拿到明确提示，而不是 404 静默失败。
    请改用 PUT /users/{user_id} 提交 {"is_active": false} 停用账号。
    """
    raise HTTPException(
        status_code=405,
        detail="账号不支持删除，请改为停用（is_active=false），历史会话与工单会保留",
    )
