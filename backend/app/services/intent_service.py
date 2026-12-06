"""NLU 意图识别服务。

文档原文有一处 bug：`keyword_intent` 那行被注释但 `_fuse_intents` 又引用它，
会导致 NameError。本实现修正为 关键词规则 + LLM 深度理解 双策略融合。
"""
import json
import re
from typing import Any, Dict, List, Optional

from app.core.config import settings
from app.schemas.intent import Entity, IntentResult
from app.services.llm_service import LLMService
from app.utils.logger import logger


class IntentService:
    INTENT_CONFIGS: Dict[str, Dict[str, Any]] = {
        "product_inquiry": {
            "name": "商品咨询",
            "keywords": ["商品", "产品", "多少钱", "价格", "怎么样", "好不好", "优惠", "活动"],
            "handler": "rag", "priority": 5,
        },
        "order_query": {
            "name": "订单查询",
            "keywords": ["订单", "查订单", "什么时候到", "发货没", "物流", "快递"],
            "handler": "tool", "priority": 8,
        },
        "refund_request": {
            "name": "退款退货",
            "keywords": ["退款", "退货", "取消订单", "不想要了", "退钱"],
            "handler": "tool", "priority": 10,
        },
        "complaint": {
            "name": "投诉建议",
            "keywords": ["投诉", "差评", "太差了", "骗子", "态度差", "垃圾"],
            "handler": "transfer", "priority": 10,
        },
        "human_agent": {
            "name": "转人工",
            "keywords": ["人工", "客服", "真人", "转人工", "人工服务"],
            "handler": "transfer", "priority": 10,
        },
        "greeting": {
            "name": "问候",
            "keywords": ["你好", "您好", "hi", "hello", "在吗"],
            "handler": "llm", "priority": 1,
        },
        # 以下三个意图专门给 LLM 深度理解兜底：没有关键词（避免与上面的规则抢命中），
        # 但配了 handler，LLM 选中后能走 RAG 而不是硬塞进 order_query。
        "shipping": {
            "name": "配送咨询",
            "keywords": ["配送", "几天到", "多久到", "送达", "发货时间"],
            "handler": "rag", "priority": 6,
        },
        "payment": {
            "name": "支付问题",
            "keywords": ["支付", "付款", "支付宝", "微信支付", "扣款"],
            "handler": "rag", "priority": 6,
        },
        "promotion": {
            "name": "优惠活动",
            "keywords": [],
            "handler": "rag", "priority": 5,
        },
        "other": {
            "name": "其他",
            "keywords": [],
            "handler": "llm", "priority": 2,
        },
        "fallback": {
            "name": "其他",
            "keywords": [], "handler": "llm", "priority": 0,
        },
    }

    # 与 INTENT_CONFIGS 保持一致，避免 LLM 选出未配置 handler 的意图
    VALID_INTENTS = list(INTENT_CONFIGS.keys())

    def __init__(self):
        self.llm_service = LLMService()

    async def recognize(
        self, text: str, user_id: Optional[int] = None
    ) -> IntentResult:
        logger.info(f"开始意图识别: {text}")

        keyword_intent = self._keyword_match(text)
        # 无 Key 时跳过 LLM 调用，直接用关键词规则（零延迟、无噪声日志）
        llm_intent = await self._llm_understand(text) if settings.llm_configured else None
        final_intent = self._fuse_intents(keyword_intent, llm_intent)
        entities = self._extract_entities(text, final_intent.intent_code)

        final_intent.entities = entities
        logger.info(f"意图识别完成: {final_intent.intent_code}")
        return final_intent

    def _keyword_match(self, text: str) -> Optional[IntentResult]:
        text_lower = text.lower()
        best: Optional[IntentResult] = None
        for intent_code, config in self.INTENT_CONFIGS.items():
            if not config["keywords"]:
                continue
            for keyword in config["keywords"]:
                if keyword.lower() in text_lower:
                    # 多关键词命中提高置信度
                    hits = sum(1 for k in config["keywords"] if k.lower() in text_lower)
                    confidence = min(0.7 + 0.05 * (hits - 1), 0.95)
                    candidate = IntentResult(
                        intent_code=intent_code,
                        intent_name=config["name"],
                        confidence=confidence,
                        handler_type=config["handler"],
                        priority=config["priority"],
                    )
                    if best is None or (
                        candidate.confidence * candidate.priority
                        > best.confidence * best.priority
                    ):
                        best = candidate
        return best

    async def _llm_understand(self, text: str) -> Optional[IntentResult]:
        prompt = (
            "分析用户输入的意图，只返回 JSON，不要其他文字。\n"
            f"用户输入：{text}\n"
            f"可选意图：{', '.join(self.VALID_INTENTS)}\n"
            "如果无法判断，请选择 other。\n"
            '返回格式：{"intent_code": "xxx", "confidence": 0.0-1.0}'
        )
        try:
            result = await self.llm_service.generate_json(prompt)
            if not result:
                return None
            code = result.get("intent_code", "other")
            if code not in self.VALID_INTENTS:
                code = "other"
            config = self.INTENT_CONFIGS.get(code)
            return IntentResult(
                intent_code=code,
                intent_name=config["name"] if config else code,
                confidence=float(result.get("confidence", 0.5)),
                handler_type=config["handler"] if config else "llm",
                priority=config["priority"] if config else 5,
            )
        except Exception as exc:  # noqa: BLE001
            logger.error(f"LLM 意图理解失败: {exc}")
            return None

    @staticmethod
    def _fuse_intents(*intents: Optional[IntentResult]) -> IntentResult:
        valid = [i for i in intents if i is not None]
        if not valid:
            return IntentResult(
                intent_code="fallback", intent_name="其他", confidence=0.5,
                handler_type="llm", priority=0,
            )
        # 关键词规则命中时优先（业务可控），否则取 LLM 结果
        keyword = next((i for i in valid if i.handler_type in ("tool", "transfer", "rag")), None)
        if keyword and keyword.confidence >= 0.6:
            return keyword
        return max(valid, key=lambda x: x.confidence * max(x.priority, 1))

    @staticmethod
    def _extract_entities(text: str, intent_code: str) -> List[Entity]:
        entities: List[Entity] = []
        for match in re.findall(r"ORDER[\w]{8,}", text.upper()):
            entities.append(Entity(type="order_no", value=match))
        for match in re.findall(r"1[3-9]\d{9}", text):
            entities.append(Entity(type="phone", value=match))
        for match in re.findall(r"\d+(?:\.\d+)?元", text):
            entities.append(Entity(type="price", value=match))
        return entities
