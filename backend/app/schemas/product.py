"""商品 schemas。"""
import json
from typing import List, Optional

from pydantic import BaseModel, field_validator


class ProductItem(BaseModel):
    sku: str
    name: str
    category: Optional[str] = None
    price: Optional[float] = None
    original_price: Optional[float] = None
    stock: Optional[int] = None
    sales: Optional[int] = None
    tags: Optional[List[str]] = None

    model_config = {"from_attributes": True}

    @field_validator("tags", mode="before")
    @classmethod
    def _parse_tags(cls, value):
        """数据库里 tags 以 JSON 字符串存储，读取时还原为列表。"""
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
                if isinstance(parsed, list):
                    return parsed
            except (json.JSONDecodeError, TypeError):
                pass
            return [t.strip() for t in value.split(",") if t.strip()] or None
        return value
