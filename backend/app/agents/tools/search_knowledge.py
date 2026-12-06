"""工具：知识库检索（基于 RAG）。

FAQ 知识库只覆盖平台政策类问题；商品参数、价格、库存存在商品表里。
因此当向量相似度表明「知识库没有真正命中」时，自动回退到商品库检索，
避免用户问商品细节时只得到一句「不知道」。
"""
from typing import Any, Dict

from app.agents.tools.base import BaseTool
from app.agents.tools.query_product import QueryProductTool
from app.core.config import settings
from app.services.rag_service import RAGService

# 判定「知识库真正命中」的分界，随 embedding 空间取值（见 config.py 注释）：
# - local 字符哈希向量：真命中 >= 0.35，无关 <= 0.25 → 0.3
# - zhipu embedding-3：真命中 >= 0.65，无关 <= 0.56 → 0.6
KNOWLEDGE_MIN_SCORE = settings.rag_min_score


class SearchKnowledgeTool(BaseTool):
    name = "search_knowledge"
    description = "从知识库检索商品信息、平台政策、常见问题等，用于回答专业问题。"

    def __init__(self):
        self.rag = RAGService()
        self.product_tool = QueryProductTool()

    async def execute(self, params: Dict[str, Any]) -> Dict[str, Any]:
        query = params.get("query") or params.get("user_message", "")
        if not query:
            return self.fail("请提供要检索的问题。")
        try:
            results = await self.rag.retrieve(query, top_k=3)
            best_score = max((r.get("score", 0.0) for r in results), default=0.0)

            context_parts = []
            if results and best_score >= KNOWLEDGE_MIN_SCORE:
                for i, item in enumerate(results, 1):
                    context_parts.append(
                        f"{i}. [{item.get('category', '')}] {item.get('question', '')}\n"
                        f"   {item.get('answer', '')}"
                    )

            products = []
            if best_score < KNOWLEDGE_MIN_SCORE:
                product_result = await self.product_tool.execute(
                    {"user_message": query}
                )
                product_data = product_result.get("data", {}).get("products") or []
                if product_result.get("success") and product_data:
                    products = product_data
                    context_parts.append(
                        f"商品库信息：\n{product_result.get('response', '')}"
                    )

            if not context_parts:
                return self.ok(
                    "知识库中暂未找到相关信息，建议转人工客服。", results=[], count=0
                )

            answer = await self.rag.generate(query, "\n\n".join(context_parts))
            return self.ok(
                answer,
                results=results,
                products=products,
                count=len(results),
            )
        except Exception as exc:  # noqa: BLE001
            return self.fail(f"知识库检索失败: {exc}")

    def parameters_schema(self) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "要检索的问题"},
            },
            "required": ["query"],
        }
