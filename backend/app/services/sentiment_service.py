"""情感分析服务：词典规则 + LLM 兜底。"""
from enum import Enum
from typing import Dict, Tuple

from app.core.config import settings
from app.services.llm_service import LLMService
from app.utils.logger import logger


class SentimentType(str, Enum):
    POSITIVE = "positive"
    NEUTRAL = "neutral"
    NEGATIVE = "negative"


class SentimentService:
    POSITIVE_WORDS = {
        "好", "不错", "满意", "喜欢", "棒", "赞", "谢谢", "感谢", "快", "方便",
        "划算", "便宜", "惊喜", "推荐", "好看", "舒服", "给力", "优秀", "靠谱",
    }
    NEGATIVE_WORDS = {
        "差", "垃圾", "失望", "生气", "投诉", "骗", "太慢", "贵", "破", "坏",
        "烦", "急", "愤怒", "差评", "坑", "退款", "退货", "没用", "问题", "不好",
    }
    NEGATORS = {"不", "没", "别", "无"}

    def __init__(self):
        self.llm_service = LLMService()

    async def analyze(self, text: str) -> Tuple[SentimentType, float]:
        score = self._rule_score(text)
        if abs(score) >= 0.3:
            sentiment = (
                SentimentType.POSITIVE if score > 0
                else SentimentType.NEGATIVE
            )
            return sentiment, round(score, 3)

        # 规则不确定时用 LLM 判断（无 Key 时跳过）
        llm_result = await self._llm_analyze(text) if settings.llm_configured else None
        if llm_result:
            return llm_result
        return SentimentType.NEUTRAL, round(score, 3)

    def _rule_score(self, text: str) -> float:
        if not text:
            return 0.0
        raw = 0.0
        total = 0
        for i, ch in enumerate(text):
            is_negated = i > 0 and text[i - 1] in self.NEGATORS
            for word in self.POSITIVE_WORDS:
                if text.startswith(word, i):
                    raw += -1 if is_negated else 1
                    total += 1
            for word in self.NEGATIVE_WORDS:
                if text.startswith(word, i):
                    raw += 1 if is_negated else -1
                    total += 1
        if total == 0:
            return 0.0
        return max(-1.0, min(raw / max(total, 3), 1.0))

    async def _llm_analyze(self, text: str):
        try:
            result = await self.llm_service.generate_json(
                '判断下列文本的情感倾向，只返回JSON：'
                '{"sentiment": "positive|neutral|negative", "score": -1.0到1.0}\n'
                f"文本：{text}"
            )
            if not result:
                return None
            sentiment = result.get("sentiment", "neutral")
            if sentiment not in ("positive", "neutral", "negative"):
                return None
            return SentimentType(sentiment), float(result.get("score", 0.0))
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"LLM 情感分析失败: {exc}")
            return None

    @staticmethod
    def to_prefix(sentiment: SentimentType) -> str:
        return {
            SentimentType.NEGATIVE: "😔 ",
            SentimentType.POSITIVE: "😊 ",
            SentimentType.NEUTRAL: "",
        }[sentiment]
