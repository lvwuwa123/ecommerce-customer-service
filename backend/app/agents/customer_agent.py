"""电商客服 Agent - 基于 ReAct 架构的完整实现。

决策链：意图识别 → 情感分析 → 策略路由（transfer/tool/rag/llm）→ 情感前缀 → 历史记录。
支持 LLM Function Calling 自动选工具，失败时回退到意图映射。
"""
import json
from typing import Any, Dict, List, Optional

from app.agents.base_agent import BaseAgent
from app.agents.prompts import SYSTEM_PROMPT, TOOL_DESCRIPTIONS
from app.agents.tools.create_ticket import CreateTicketTool
from app.agents.tools.query_order import QueryOrderTool
from app.agents.tools.query_product import QueryProductTool
from app.agents.tools.refund_tool import RefundTool
from app.agents.tools.search_knowledge import SearchKnowledgeTool
from app.agents.tools.transfer_human import TransferHumanTool
from app.core.config import settings
from app.schemas.intent import IntentResult
from app.services.intent_service import IntentService
from app.services.llm_service import LLMService
from app.services.rag_service import RAGService
from app.services.sentiment_service import SentimentService, SentimentType
from app.utils.logger import logger


class CustomerServiceAgent(BaseAgent):
    """电商客服 ReAct Agent。"""

    HANDLER_TO_TOOL = {
        "order_query": "query_order",
        "refund_request": "refund",
        "complaint": "transfer_human",
        "human_agent": "transfer_human",
    }

    def __init__(self, session_id: str, user_id: Optional[int] = None):
        super().__init__(session_id, user_id)
        self.intent_service = IntentService()
        self.sentiment_service = SentimentService()
        self.rag_service = RAGService()
        self.llm_service = LLMService()
        self._init_tools()

    def _init_tools(self) -> None:
        self.register_tool(SearchKnowledgeTool())
        self.register_tool(QueryOrderTool())
        self.register_tool(QueryProductTool())
        self.register_tool(RefundTool())
        self.register_tool(TransferHumanTool())
        self.register_tool(CreateTicketTool())

    async def chat(self, user_message: str) -> Dict[str, Any]:
        logger.info(f"Agent 处理: {user_message}")

        # 1. 意图识别
        intent_result = await self.intent_service.recognize(user_message, self.user_id)

        # 2. 情感分析
        sentiment, sentiment_score = await self.sentiment_service.analyze(user_message)

        # 3. 负面情绪强触发转人工（按配置）
        if (
            sentiment == SentimentType.NEGATIVE
            and sentiment_score <= settings.TRANSFER_NEGATIVE_THRESHOLD
            and intent_result.handler_type != "transfer"
        ):
            intent_result.handler_type = "transfer"
            intent_result.intent_code = "complaint"
            intent_result.intent_name = "投诉建议"

        # 4. 策略路由
        tool_calls: List[Dict[str, Any]] = []
        if intent_result.handler_type == "transfer":
            response = await self._handle_transfer(intent_result, tool_calls, user_message)
        elif intent_result.handler_type == "tool":
            response = await self._handle_with_tools(
                intent_result, user_message, tool_calls
            )
        elif intent_result.handler_type == "rag":
            response = await self._handle_with_rag(user_message, tool_calls)
        else:
            response = await self._handle_with_llm(user_message, tool_calls)

        # 5. 情感前缀
        response = self.sentiment_service.to_prefix(sentiment) + response

        # 6. 记录历史
        self.add_history("user", user_message)
        self.add_history("assistant", response)

        return {
            "response": response,
            "intent": intent_result.model_dump(),
            "sentiment": sentiment.value,
            "sentiment_score": sentiment_score,
            "suggested_actions": self._suggest_actions(intent_result),
            "extra": {"tool_calls": tool_calls},
        }

    async def _handle_transfer(
        self, intent_result: IntentResult, tool_calls: list, user_message: str = ""
    ) -> str:
        logger.info(f"触发转人工: {intent_result.intent_code}")
        result = await self.run_tool("transfer_human", {
            "session_id": self.session_id,
            "user_message": user_message,
            "reason": f"[{intent_result.intent_code}] {user_message}",
        })
        tool_calls.append({"tool": "transfer_human", "result": result})
        return result.get("response", "已为您转接人工客服，请稍候。")

    async def _handle_with_tools(
        self, intent_result: IntentResult, user_message: str, tool_calls: list
    ) -> str:
        tool_name = self.HANDLER_TO_TOOL.get(intent_result.intent_code)
        if not tool_name:
            return await self._handle_with_llm(user_message, tool_calls)

        result = await self.run_tool(tool_name, {
            "user_message": user_message,
            "user_id": self.user_id,
            "session_id": self.session_id,
        })
        tool_calls.append({"tool": tool_name, "result": result})
        response = result.get("response", "处理完成")

        # 工具返回的内容用 LLM 润色为更自然的客服口吻；
        # 未配置 Key 时直接使用工具的原始话术，避免降级文案把真实结果覆盖掉。
        if result.get("success") and settings.llm_configured:
            polish_prompt = (
                "你是电商客服小e。请把下面的查询结果整理成一段自然、亲切、简洁的客服回复，"
                "保留所有关键信息（订单号、金额、状态、物流单号等），不要编造新信息。\n\n"
                f"用户问题：{user_message}\n查询结果：{response}\n回复："
            )
            polished = await self.llm_service.generate(polish_prompt, temperature=0.5)
            if polished and not polished.startswith("抱歉，服务"):
                return polished
        return response

    async def _handle_with_rag(self, user_message: str, tool_calls: list) -> str:
        result = await self.run_tool("search_knowledge", {
            "query": user_message, "user_message": user_message,
        })
        tool_calls.append({"tool": "search_knowledge", "result": result})
        return result.get("response", "抱歉，暂时无法查询到相关信息。")

    async def _handle_with_llm(self, user_message: str, tool_calls: list) -> str:
        """通用对话：先尝试 Function Calling，失败则用普通多轮对话。"""
        if not settings.llm_configured:
            # 本地演示模式：greeting / 兜底意图返回能力引导语，
            # 而不是「模型服务尚未配置」这类无法继续对话的提示。
            return (
                "您好，我是智能客服小e。我可以帮您查询订单与物流、办理退款、"
                "了解商品与优惠活动，也可以为您转接人工客服。请告诉我具体需求吧。"
            )

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            *self.conversation_history[-8:],
            {"role": "user", "content": user_message},
        ]

        # Function Calling 尝试
        fc_result = await self.llm_service.chat(
            messages, tools=TOOL_DESCRIPTIONS
        )
        tool_calls_raw = fc_result.get("tool_calls", [])

        if tool_calls_raw:
            import json as _json
            for call in tool_calls_raw[:3]:  # 最多 3 个工具
                try:
                    func = call.get("function", {})
                    name = func.get("name")
                    args = _json.loads(func.get("arguments", "{}"))
                    if name in self.tools:
                        args.setdefault("user_message", user_message)
                        args.setdefault("user_id", self.user_id)
                        args.setdefault("session_id", self.session_id)
                        result = await self.run_tool(name, args)
                        tool_calls.append({"tool": name, "result": result})
                except (ValueError, TypeError) as exc:
                    logger.warning(f"工具调用参数解析失败: {exc}")

            if tool_calls:
                # 把工具结果喂回 LLM 生成最终回复
                tool_summary = "\n".join(
                    f"{tc['tool']}: {tc['result'].get('response', '')}"
                    for tc in tool_calls
                )
                messages.append({
                    "role": "user",
                    "content": f"工具查询结果：\n{tool_summary}\n请基于以上结果回答用户：{user_message}",
                })
                final = await self.llm_service.chat_text(messages)
                if final and not final.startswith("抱歉，服务"):
                    return final

        content = fc_result.get("content", "")
        if content and not content.startswith("抱歉，服务"):
            return content
        return "您好，请问有什么可以帮您？"

    @staticmethod
    def _suggest_actions(intent_result: IntentResult) -> list:
        mapping = {
            "order_query": ["查询物流", "修改地址"],
            "refund_request": ["申请退款", "退款政策"],
            "product_inquiry": ["查看优惠", "对比商品"],
            "complaint": ["转人工客服", "提交投诉"],
            "human_agent": ["转人工客服"],
        }
        return mapping.get(intent_result.intent_code, ["常见问题", "转人工客服"])

    def get_info(self) -> Dict[str, Any]:
        return {
            "name": "小e",
            "personality": "专业、友好、有耐心",
            "tools": [t.to_definition() for t in self.tools.values()],
            "max_iterations": settings.AGENT_MAX_ITERATIONS,
        }
