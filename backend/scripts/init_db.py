"""初始化数据库：建表 + 写入种子数据（订单/商品/FAQ/演示用户）。

用法：
    python scripts/init_db.py
"""
import asyncio
import json
import os
import sys
from pathlib import Path

from passlib.context import CryptContext
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.database import AsyncSessionLocal, engine, init_db  # noqa: E402
from app.core.security import get_password_hash  # noqa: E402
from app.models import (  # noqa: E402
    User, KnowledgeItem, Order, Product, Ticket, ChatSession,
)
from app.utils.logger import logger  # noqa: E402

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ROOT = Path(__file__).resolve().parents[2]


def _find_faq_file() -> Path:
    """定位 knowledge_base/faqs.json。

    容器内 WORKDIR=/app，脚本位于 /app/scripts，parents[2] 会指向 / 导致找不到文件，
    因此按「项目根 / 容器挂载点 / 显式环境变量」多候选查找。
    """
    candidates = []
    env_path = os.getenv("KNOWLEDGE_BASE_FILE")
    if env_path:
        candidates.append(Path(env_path))
    candidates += [
        ROOT / "knowledge_base" / "faqs.json",
        Path("/app/knowledge_base/faqs.json"),
        Path.cwd() / "knowledge_base" / "faqs.json",
        Path.cwd().parent / "knowledge_base" / "faqs.json",
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError(
        "未找到 knowledge_base/faqs.json，请确认已挂载 /app/knowledge_base "
        f"或设置 KNOWLEDGE_BASE_FILE。已尝试：{[str(c) for c in candidates]}"
    )

DEMO_PRODUCTS = [
    dict(sku="SKU-1001", name="无线降噪耳机 Pro", category="数码配件",
         description="主动降噪，续航30小时，蓝牙5.3", price=599.0,
         original_price=799.0, stock=128, sales=2381, tags='["降噪","热销","包邮"]'),
    dict(sku="SKU-1002", name="智能手环 6", category="智能穿戴",
         description="心率血氧监测，14天续航，5ATM防水", price=249.0,
         original_price=299.0, stock=342, sales=1890, tags='["运动","健康"]'),
    dict(sku="SKU-1003", name="便携咖啡机", category="家居生活",
         description="一键萃取，随行便携，USB充电", price=199.0,
         original_price=259.0, stock=76, sales=954, tags='["咖啡","便携","新品"]'),
    dict(sku="SKU-1004", name="轻量登山背包 28L", category="户外运动",
         description="防泼水面料，透气背负，多仓收纳", price=329.0,
         original_price=399.0, stock=54, sales=612, tags='["户外","登山"]'),
    dict(sku="SKU-2001", name="纯棉基础款T恤", category="服饰",
         description="精梳棉，柔软透气，多色可选", price=89.0,
         original_price=129.0, stock=520, sales=4320, tags='["基础款","包邮"]'),
]

DEMO_ORDERS = [
    dict(order_no="ORDER202612010001", user_id=1, product_name="无线降噪耳机 Pro",
         product_sku="SKU-1001", quantity=1, amount=599.0, status="shipped",
         receiver_name="张三", receiver_phone="13800138000",
         address="北京市朝阳区建国路88号", tracking_no="SF1234567890", carrier="顺丰速运"),
    dict(order_no="ORDER202612030002", user_id=1, product_name="智能手环 6",
         product_sku="SKU-1002", quantity=2, amount=498.0, status="delivered",
         receiver_name="张三", receiver_phone="13800138000",
         address="北京市朝阳区建国路88号", tracking_no="YT9876543210", carrier="圆通速递"),
    dict(order_no="ORDER202612050003", user_id=1, product_name="便携咖啡机",
         product_sku="SKU-1003", quantity=1, amount=199.0, status="paid",
         receiver_name="张三", receiver_phone="13800138000",
         address="北京市朝阳区建国路88号", tracking_no=None, carrier=None),
]


async def seed() -> None:
    await init_db()
    async with AsyncSessionLocal() as db:
        # 用户
        result = await db.execute(select(User).where(User.username == "demo"))
        if result.scalar_one_or_none() is None:
            db.add(User(
                username="demo",
                email="demo@example.com",
                hashed_password=get_password_hash("demo1234"),
                nickname="演示用户",
            ))
            logger.info("已创建演示用户 demo / demo1234")

        # 商品
        result = await db.execute(select(Product).limit(1))
        if result.scalar_one_or_none() is None:
            for p in DEMO_PRODUCTS:
                db.add(Product(**p))
            logger.info(f"已导入 {len(DEMO_PRODUCTS)} 个演示商品")

        # 订单
        result = await db.execute(select(Order).limit(1))
        if result.scalar_one_or_none() is None:
            for o in DEMO_ORDERS:
                db.add(Order(**o))
            logger.info(f"已导入 {len(DEMO_ORDERS)} 个演示订单")

        # FAQ 知识库
        result = await db.execute(select(KnowledgeItem).limit(1))
        if result.scalar_one_or_none() is None:
            faq_path = _find_faq_file()
            with open(faq_path, "r", encoding="utf-8") as f:
                faqs = json.load(f)
            for item in faqs:
                db.add(KnowledgeItem(**item))
            logger.info(f"已导入 {len(faqs)} 条 FAQ 知识")

        await db.commit()
    await engine.dispose()
    logger.info("数据库初始化完成")


if __name__ == "__main__":
    asyncio.run(seed())
