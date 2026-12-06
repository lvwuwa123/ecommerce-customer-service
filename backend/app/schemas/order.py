"""订单 schemas。"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel


class OrderItem(BaseModel):
    order_no: str
    product_name: Optional[str] = None
    amount: Optional[float] = None
    status: Optional[str] = None
    tracking_no: Optional[str] = None
    carrier: Optional[str] = None
    created_at: Optional[datetime] = None

    model_config = {"from_attributes": True}
