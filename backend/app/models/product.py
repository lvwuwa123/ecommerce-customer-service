"""商品模型。"""
from sqlalchemy import Column, DateTime, Float, Integer, String, Text
from sqlalchemy.sql import func

from app.core.database import Base


class Product(Base):
    __tablename__ = "products"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    sku = Column(String(64), unique=True, index=True, nullable=False)
    name = Column(String(200), nullable=False)
    category = Column(String(64), index=True, nullable=True)
    description = Column(Text, nullable=True)
    price = Column(Float, default=0.0)
    original_price = Column(Float, default=0.0)
    stock = Column(Integer, default=0)
    sales = Column(Integer, default=0)
    tags = Column(Text, nullable=True)  # JSON array
    status = Column(String(16), default="on_sale")
    created_at = Column(DateTime, server_default=func.now())
