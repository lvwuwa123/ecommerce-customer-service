"""RAG 检索增强生成服务。

真实流程：query 向量化 → 向量库检索 → MySQL 关键词兜底 → 组装上下文 → LLM 生成。
"""
import re
from typing import Any, Dict, List, Optional

from sqlalchemy import or_, select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import KnowledgeItem
from app.services.embedding_service import EmbeddingService
from app.services.llm_service import LLMService
from app.services.vector_store import vector_store
from app.utils.logger import logger


class RAGService:
    def __init__(self):
        self.embedding_service = EmbeddingService()
        self.llm_service = LLMService()

    async def retrieve(
        self, query: str, top_k: int = 5, filters: Optional[Dict] = None
    ) -> List[Dict[str, Any]]:
        """检索相关文档，返回带 score 的列表。"""
        logger.info(f"RAG 检索: {query}")
        query_embedding = (await self.embedding_service.encode([query]))[0]
        # 最低相似度随 embedding 空间取值（local 哈希向量区分度低、分数低；
        # zhipu 语义向量整体分数偏高），避免把完全无关的文档当成命中
        results = await vector_store.search(
            query_embedding, top_k=top_k, threshold=settings.rag_filter_threshold
        )

        # 向量库为空/无有效结果时，回退数据库关键词检索
        if not results:
            results = await self._mysql_fallback(query, top_k)

        return results

    async def _mysql_fallback(self, query: str, top_k: int) -> List[Dict[str, Any]]:
        try:
            async with AsyncSessionLocal() as db:
                tokens = [t for t in query if not t.isspace()]
                stmt = select(KnowledgeItem).where(KnowledgeItem.enabled == 1)
                if tokens:
                    conditions = [
                        KnowledgeItem.question.like(f"%{t}%")
                        for t in tokens[:8]
                    ] + [
                        KnowledgeItem.keywords.like(f"%{t}%")
                        for t in tokens[:8]
                    ]
                    stmt = stmt.where(or_(*conditions))
                result = await db.execute(stmt.limit(top_k))
                items = result.scalars().all()
                out = []
                for item in items:
                    score = self._keyword_score(query, item)
                    out.append({
                        "question": item.question,
                        "answer": item.answer,
                        "category": item.category,
                        "keywords": item.keywords,
                        "source_file": item.source_file or "",
                        "source_page": int(item.source_page or 0),
                        "chunk_index": int(item.chunk_index or 0),
                        "score": score,
                    })
                out.sort(key=lambda x: x["score"], reverse=True)
                return out
        except Exception as exc:  # noqa: BLE001
            logger.error(f"MySQL 知识库检索失败: {exc}")
            return []

    @staticmethod
    def _keyword_score(query: str, item: KnowledgeItem) -> float:
        text = f"{item.question or ''} {item.keywords or ''}".lower()
        hits = sum(1 for ch in set(query.lower()) if ch in text)
        return round(min(hits / max(len(set(query)), 1), 1.0), 3)

    @staticmethod
    def _source_label(item: Dict[str, Any]) -> str:
        """来源标签：文档切块返回「文件名 第N页」，FAQ 返回空串。"""
        src = (item.get("source_file") or "").strip()
        if not src:
            return ""
        page = int(item.get("source_page") or 0)
        return f"{src} 第{page}页" if page > 0 else src

    def format_context(self, results: List[Dict[str, Any]]) -> str:
        if not results:
            return ""
        parts = []
        for i, item in enumerate(results, 1):
            source = self._source_label(item)
            lines = [
                f"【文档 {i}】相似度: {item.get('score', 0):.2f}",
                f"分类: {item.get('category', '')}",
            ]
            if source:
                lines.append(f"来源: {source}")
            lines.append(f"问题: {item.get('question', '')}")
            lines.append(f"答案: {item.get('answer', '')}")
            parts.append("\n".join(lines))
        return "\n\n".join(parts)

    async def retrieve_context(self, query: str, top_k: int = 3) -> str:
        results = await self.retrieve(query, top_k)
        return self.format_context(results)

    async def generate(self, query: str, context: str) -> str:
        """基于检索结果生成回答。

        配置了 GLM Key 时交给大模型润色；未配置（本地演示模式）时直接把
        知识库命中的答案整理成客服口吻，保证零配置下 RAG 链路依然可用。
        """
        if not context:
            if not settings.llm_configured:
                return "知识库中暂时没有找到相关内容，需要我帮您转接人工客服吗？"
            return await self.llm_service.generate(f"请回答用户问题：{query}")

        if not settings.llm_configured:
            return self._local_answer_from_context(context)

        prompt = (
            "请严格基于以下知识库内容回答用户问题。如果知识库中没有答案，"
            "请如实说明不知道，不要编造。回答要求简洁专业、口语化。\n\n"
            "如果知识片段标注了「来源」，请在回答末尾用「（来源：xxx 第N页）」"
            "的格式注明引用出处；没有标注来源的片段不必注明。\n\n"
            f"知识库内容：\n{context}\n\n用户问题：{query}\n\n回答："
        )
        return await self.llm_service.generate(prompt)

    @staticmethod
    def _local_answer_from_context(context: str) -> str:
        """从检索上下文中抽取答案文本，兼容两种上下文格式。"""
        answers = re.findall(r"答案[:：]\s*([^\n]+)", context)
        if not answers:
            lines = [ln.strip() for ln in context.splitlines() if ln.strip()]
            for idx, line in enumerate(lines):
                if re.match(r"^\d+\.\s*\[", line) and idx + 1 < len(lines):
                    nxt = lines[idx + 1]
                    if not nxt.startswith("【文档") and not nxt.startswith("分类:"):
                        answers.append(nxt)
        if not answers:
            # 上下文里没有标准「答案:」字段（例如商品库信息）时，直接回传上下文
            trimmed = context.strip()
            if trimmed:
                return f"为您查到以下信息：\n{trimmed[:600]}"
            return "抱歉，暂时没有查到相关信息，需要我帮您转接人工客服吗？"
        body = "\n".join(f"{i}. {a}" for i, a in enumerate(answers[:3], 1))
        return f"根据知识库为您查到以下信息：\n{body}\n\n还有其他问题可以随时问我。"

    async def answer(self, query: str, top_k: int = 3) -> str:
        """检索 + 生成一步到位。"""
        context = await self.retrieve_context(query, top_k)
        return await self.generate(query, context)

    async def add_document(self, document: Dict[str, Any]) -> str:
        text = f"{document.get('question', '')} {document.get('answer', '')}"
        embedding = (await self.embedding_service.encode([text]))[0]
        ids = await vector_store.insert([document], [embedding])
        return ids[0] if ids else ""

    async def add_documents(self, documents: List[Dict[str, Any]]) -> List[str]:
        """批量入库（文档上传切块用），返回 vector_id 列表。

        批量编码只调一次 embedding 接口，避免逐条请求触发限流。
        """
        if not documents:
            return []
        texts = [
            f"{d.get('question', '')} {d.get('answer', '')}" for d in documents
        ]
        vectors = await self.embedding_service.encode(texts)
        if len(vectors) != len(documents):
            raise ValueError(
                f"向量条数与文档条数不符：{len(vectors)} != {len(documents)}"
            )
        return await vector_store.insert(documents, vectors)

    async def delete_vectors(self, vector_ids: List[str]) -> int:
        """删除向量（同时清 Milvus 与进程内本地库），返回删除条数。"""
        return await vector_store.delete(vector_ids)
