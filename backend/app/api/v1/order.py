"""订单 API。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select

from app.api.deps import get_current_user_id
from app.core.database import AsyncSessionLocal
from app.models import Order
from app.schemas.order import OrderItem

router = APIRouter()


@router.get("/{order_no}", response_model=OrderItem, summary="查询订单")
async def get_order(order_no: str):
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(Order).where(Order.order_no == order_no))
        order = result.scalar_one_or_none()
        if not order:
            raise HTTPException(status_code=404, detail="订单不存在")
        return order


@router.get("/user/me", summary="我的订单")
async def my_orders(user_id: int | None = Depends(get_current_user_id)):
    async with AsyncSessionLocal() as db:
        stmt = select(Order).order_by(Order.created_at.desc()).limit(20)
        if user_id:
            stmt = stmt.where(Order.user_id == user_id)
        result = await db.execute(stmt)
        return [
            OrderItem.model_validate(o).model_dump()
            for o in result.scalars().all()
        ]
