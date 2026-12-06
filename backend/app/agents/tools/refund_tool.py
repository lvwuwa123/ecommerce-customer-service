"""工具：退款退货（含取消订单）。"""
import re
from typing import Any, Dict

from sqlalchemy import select

from app.agents.tools.base import BaseTool
from app.core.database import AsyncSessionLocal
from app.models import Order


class RefundTool(BaseTool):
    name = "refund"
    description = "处理取消订单、退款退货申请，或查询退款政策与进度。"

    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        message: str = params.get("user_message", "")
        user_id = params.get("user_id")
        match = re.findall(r"ORDER[\w]{8,}", message.upper())
        order_no = params.get("order_no") or (match[0] if match else None)

        is_cancel = any(w in message for w in ["取消订单", "撤单", "不要了"])
        is_apply = any(w in message for w in ["退款", "退货", "退钱"])

        if not order_no and (is_cancel or is_apply):
            return self.ok(
                "我可以帮您办理退款退货。请提供订单号（ORDER 开头的编号），"
                "或告诉我您要处理的是哪笔订单。\n\n"
                "退款政策：7天无理由退换，审核通过后微信/支付宝1-3个工作日到账，银行卡3-7个工作日。"
            )

        try:
            async with AsyncSessionLocal() as db:
                query = select(Order)
                if order_no:
                    query = query.where(Order.order_no == order_no)
                elif user_id:
                    query = query.where(Order.user_id == user_id).where(
                        Order.status.in_(["paid", "shipped"])
                    )
                else:
                    query = query.where(Order.status.in_(["paid", "shipped"]))
                result = await db.execute(query.order_by(Order.created_at.desc()).limit(1))
                order = result.scalar_one_or_none()

            if not order:
                return self.ok("未找到可退款的订单，请确认订单号或联系人工客服。")

            if is_cancel and order.status in ("paid", "pending_payment"):
                async with AsyncSessionLocal() as db:
                    result = await db.execute(select(Order).where(Order.id == order.id))
                    target = result.scalar_one_or_none()
                    if target:
                        target.status = "cancelled"
                        await db.commit()
                return self.ok(
                    f"订单 {order.order_no} 已成功取消，退款将原路退回，预计1-3个工作日到账。",
                    order_no=order.order_no, action="cancelled",
                )

            if is_apply:
                return self.ok(
                    f"已为您登记订单 {order.order_no} 的退款申请，"
                    "客服将在24小时内审核。退款政策：7天无理由，商品需保持完好。",
                    order_no=order.order_no, action="refund_requested",
                )

            return self.ok(
                f"订单 {order.order_no} 当前状态不支持直接退款，如有疑问可转人工客服处理。"
            )
        except Exception as exc:  # noqa: BLE001
            return self.fail(f"退款处理失败: {exc}")
