"""工具：商品查询。"""
import json
from typing import Any, Dict, List

from sqlalchemy import or_, select

from app.agents.tools.base import BaseTool
from app.core.database import AsyncSessionLocal
from app.models import Product


class QueryProductTool(BaseTool):
    name = "query_product"
    description = "搜索商品、查询价格库存、了解促销活动。"

    KEYWORDS = [
        "耳机", "手环", "咖啡机", "背包", "T恤", "手机", "电脑", "手表",
        "数码", "服饰", "家居", "户外", "运动", "优惠", "活动", "促销",
    ]

    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        message: str = params.get("user_message", "")
        keywords: List[str] = params.get("keywords", [])
        if not keywords:
            keywords = [kw for kw in self.KEYWORDS if kw in message]

        try:
            async with AsyncSessionLocal() as db:
                stmt = select(Product).where(Product.status == "on_sale")
                if keywords:
                    conditions = []
                    for kw in keywords:
                        pattern = f"%{kw}%"
                        conditions.extend([
                            Product.name.like(pattern),
                            Product.category.like(pattern),
                            Product.tags.like(pattern),
                        ])
                    stmt = stmt.where(or_(*conditions))
                result = await db.execute(stmt.order_by(Product.sales.desc()).limit(5))
                products = result.scalars().all()

            if not products:
                return self.ok(
                    "暂时没有找到匹配的商品，可以说下具体想找什么，或联系人工客服。"
                )

            lines = []
            data = []
            for p in products:
                promo = (
                    f"原价 ¥{p.original_price:.0f}，现价 ¥{p.price:.0f}"
                    if p.original_price and p.original_price > p.price
                    else f"¥{p.price:.0f}"
                )
                stock = "有货" if p.stock and p.stock > 0 else "暂时缺货"
                lines.append(
                    f"【{p.name}】{p.category or ''}，{promo}，{stock}，已售 {p.sales or 0} 件"
                )
                if p.description:
                    # 商品参数（续航/材质/规格等）只有 description 里有，必须一并给出
                    lines.append(f"   商品参数：{p.description}")
                data.append({
                    "sku": p.sku, "name": p.name, "price": p.price,
                    "original_price": p.original_price, "stock": p.stock,
                    "description": p.description,
                })
            return self.ok("\n".join(lines), products=data, count=len(data))
        except Exception as exc:  # noqa: BLE001
            return self.fail(f"商品查询失败: {exc}")

    def parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "keywords": {"type": "array", "items": {"type": "string"},
                             "description": "搜索关键词"},
                "user_message": {"type": "string", "description": "用户消息"},
            },
            "required": [],
        }
