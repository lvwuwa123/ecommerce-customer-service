"""订单模型。"""
from sqlalchemy import Column, DateTime, Enum, Float, Integer, String
from sqlalchemy.sql import func

from app.core.database import Base


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    order_no = Column(String(64), unique=True, index=True, nullable=False)
    user_id = Column(Integer, index=True, nullable=False)
    product_name = Column(String(200), nullable=True)
    product_sku = Column(String(64), nullable=True)
    quantity = Column(Integer, default=1)
    amount = Column(Float, default=0.0)
    status = Column(
        Enum(
            "pending_payment", "paid", "shipped", "delivered",
            "refunding", "refunded", "cancelled",
            name="order_status",
        ),
        default="paid",
    )
    receiver_name = Column(String(64), nullable=True)
    receiver_phone = Column(String(32), nullable=True)
    address = Column(String(300), nullable=True)
    tracking_no = Column(String(64), nullable=True)
    carrier = Column(String(64), nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
