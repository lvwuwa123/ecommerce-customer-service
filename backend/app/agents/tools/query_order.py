"""工具：订单查询。"""
import json
import re
from typing import Any, Dict, Optional

from sqlalchemy import or_, select

from app.agents.tools.base import BaseTool
from app.core.database import AsyncSessionLocal
from app.models import Order

STATUS_MAP = {
    "pending_payment": "待付款",
    "paid": "已付款/待发货",
    "shipped": "已发货",
    "delivered": "已签收",
    "refunding": "退款中",
    "refunded": "已退款",
    "cancelled": "已取消",
}


class QueryOrderTool(BaseTool):
    name = "query_order"
    description = "查询用户订单状态、物流信息。可按订单号精确查询，或查询用户最近订单。"

    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        user_id: Optional[int] = params.get("user_id")
        message: str = params.get("user_message", "")
        order_no_match = re.findall(r"ORDER[\w]{8,}", message.upper())
        order_no = params.get("order_no") or (order_no_match[0] if order_no_match else None)

        try:
            async with AsyncSessionLocal() as db:
                if order_no:
                    result = await db.execute(
                        select(Order).where(Order.order_no == order_no)
                    )
                    orders = result.scalars().all()
                else:
                    query = select(Order)
                    if user_id:
                        query = query.where(Order.user_id == user_id)
                    query = query.order_by(Order.created_at.desc()).limit(5)
                    result = await db.execute(query)
                    orders = result.scalars().all()

            if not orders:
                return self.ok(
                    "未查询到相关订单。请提供订单号（格式如 ORDER202612010001）或确认用户身份。",
                    orders=[],
                )

            lines = []
            data = []
            for order in orders:
                status = STATUS_MAP.get(order.status, order.status)
                tracking = (
                    f"，物流单号 {order.tracking_no}（{order.carrier}）"
                    if order.tracking_no else ""
                )
                lines.append(
                    f"订单 {order.order_no}：{order.product_name} × {order.quantity}，"
                    f"金额 ¥{order.amount:.2f}，状态【{status}】{tracking}"
                )
                data.append({
                    "order_no": order.order_no,
                    "product_name": order.product_name,
                    "amount": order.amount,
                    "status": status,
                    "tracking_no": order.tracking_no,
                })
            return self.ok("\n".join(lines), orders=data, count=len(data))
        except Exception as exc:  # noqa: BLE001
            return self.fail(f"订单查询失败: {exc}")

    def parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "order_no": {"type": "string", "description": "订单号，可选"},
                "user_message": {"type": "string", "description": "用户消息"},
            },
            "required": [],
        }
