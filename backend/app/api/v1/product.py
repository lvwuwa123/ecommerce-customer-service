"""商品 API。"""
from fastapi import APIRouter, Query
from sqlalchemy import or_, select

from app.core.database import AsyncSessionLocal
from app.models import Product
from app.schemas.product import ProductItem

router = APIRouter()


@router.get("/search", summary="搜索商品")
async def search_products(
    keyword: str = Query(default="", description="搜索关键词"),
    limit: int = Query(default=10, le=50),
):
    async with AsyncSessionLocal() as db:
        stmt = select(Product).where(Product.status == "on_sale")
        if keyword:
            pattern = f"%{keyword}%"
            stmt = stmt.where(or_(
                Product.name.like(pattern),
                Product.category.like(pattern),
                Product.tags.like(pattern),
            ))
        result = await db.execute(stmt.order_by(Product.sales.desc()).limit(limit))
        products = result.scalars().all()
        # schema 中的 validator 会把数据库里的 JSON 字符串 tags 还原为列表
        return [ProductItem.model_validate(p).model_dump() for p in products]
