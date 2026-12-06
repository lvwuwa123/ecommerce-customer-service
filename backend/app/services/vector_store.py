"""向量存储抽象层：优先 Milvus，不可用时自动降级到本地内存向量库。

这样即使 Docker 里的 Milvus 尚未就绪，RAG 依然能工作。
"""
import math
import uuid
from typing import Any, Dict, List, Optional, Sequence

from app.core.config import settings
from app.utils.logger import logger

try:
    from pymilvus import (
        Collection,
        CollectionSchema,
        DataType,
        FieldSchema,
        connections,
        utility,
    )
    MILVUS_AVAILABLE = True
except ImportError:  # pragma: no cover
    MILVUS_AVAILABLE = False


class LocalVectorStore:
    """进程内向量库（余弦相似度）。"""

    def __init__(self, dim: int):
        self.dim = dim
        self.items: List[Dict[str, Any]] = []

    async def reset(self) -> None:
        self.items = []

    async def delete(self, ids: List[str]) -> int:
        """按 vector_id 删除，返回实际删除条数。"""
        if not ids:
            return 0
        target = set(ids)
        before = len(self.items)
        self.items = [it for it in self.items if it["id"] not in target]
        return before - len(self.items)

    async def insert(self, documents: List[Dict[str, Any]], vectors: List[List[float]]) -> List[str]:
        ids: List[str] = []
        for idx, doc in enumerate(documents):
            # 主键必须全局唯一：只用 idx+question 哈希会在重复上传同一文档时撞主键
            vec_id = f"vec_{uuid.uuid4().hex[:16]}"
            self.items.append({
                "id": vec_id,
                "vector": vectors[idx] if idx < len(vectors) else [0.0] * self.dim,
                "document": doc,
            })
            ids.append(vec_id)
        return ids

    async def search(
        self, query_vector: List[float], top_k: int = 5,
        threshold: float = 0.0,
    ) -> List[Dict[str, Any]]:
        scored = []
        for item in self.items:
            score = self._cosine(query_vector, item["vector"])
            if score >= threshold:
                scored.append({**item["document"], "score": round(score, 4)})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:top_k]

    @staticmethod
    def _cosine(a: Sequence[float], b: Sequence[float]) -> float:
        if not a or not b:
            return 0.0
        dot = sum(x * y for x, y in zip(a, b))
        na = math.sqrt(sum(x * x for x in a))
        nb = math.sqrt(sum(y * y for y in b))
        return dot / (na * nb) if na and nb else 0.0


class VectorStore:
    def __init__(self):
        self.dim = settings.EMBEDDING_DIM
        self.collection_name = settings.MILVUS_COLLECTION
        self.local = LocalVectorStore(self.dim)
        self._milvus_connected = False
        self._collection: Optional[Any] = None
        self._connect_milvus()

    @property
    def using_local(self) -> bool:
        """是否运行在进程内向量库（Milvus 不可用时的降级模式）。"""
        return not self._milvus_connected

    def _connect_milvus(self) -> None:
        if not MILVUS_AVAILABLE:
            logger.warning("pymilvus 未安装，向量库使用本地内存实现")
            return
        try:
            connections.connect(
                alias="default",
                host=settings.MILVUS_HOST,
                port=str(settings.MILVUS_PORT),
                timeout=3,
            )
            if not utility.has_collection(self.collection_name):
                fields = [
                    FieldSchema(name="id", dtype=DataType.VARCHAR, is_primary=True, max_length=128),
                    FieldSchema(name="vector", dtype=DataType.FLOAT_VECTOR, dim=self.dim),
                    FieldSchema(name="question", dtype=DataType.VARCHAR, max_length=1000),
                    FieldSchema(name="answer", dtype=DataType.VARCHAR, max_length=4000),
                    FieldSchema(name="category", dtype=DataType.VARCHAR, max_length=200),
                    FieldSchema(name="keywords", dtype=DataType.VARCHAR, max_length=1000),
                    # 来源溯源字段：FAQ 手工条目为空串/0
                    FieldSchema(name="source_file", dtype=DataType.VARCHAR, max_length=255),
                    FieldSchema(name="source_page", dtype=DataType.INT64),
                    FieldSchema(name="chunk_index", dtype=DataType.INT64),
                ]
                schema = CollectionSchema(fields, description="电商客服知识库")
                self._collection = Collection(self.collection_name, schema)
                self._collection.create_index(
                    "vector", {"index_type": "FLAT", "metric_type": "COSINE", "params": {}}
                )
            else:
                self._collection = Collection(self.collection_name)
            self._collection.load()
            self._milvus_connected = True
            logger.info("Milvus 向量库连接成功")
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"Milvus 不可用，使用本地内存向量库: {exc}")
            self._milvus_connected = False

    async def reset(self) -> None:
        await self.local.reset()
        if self._milvus_connected and self._collection:
            try:
                self._collection.drop()
                self._connect_milvus()
            except Exception as exc:  # noqa: BLE001
                logger.warning(f"Milvus reset 失败: {exc}")

    async def delete(self, ids: List[str]) -> int:
        """按 vector_id 删除向量，返回 Milvus 侧实际删除条数。

        用于知识条目删除时同步清理向量，避免留下悬空向量污染检索结果。
        """
        if not ids:
            return 0
        removed = await self.local.delete(ids)
        if self._milvus_connected and self._collection:
            try:
                expr = "id in [" + ", ".join(f'"{i}"' for i in ids) + "]"
                self._collection.delete(expr=expr)
                self._collection.flush()
            except Exception as exc:  # noqa: BLE001
                logger.warning(f"Milvus 删除向量失败: {exc}")
        return removed

    async def insert(self, documents: List[Dict[str, Any]], vectors: List[List[float]]) -> List[str]:
        ids = await self.local.insert(documents, vectors)
        if self._milvus_connected and self._collection:
            try:
                entities = [
                    ids,
                    vectors,
                    [d.get("question", "")[:1000] for d in documents],
                    [d.get("answer", "")[:4000] for d in documents],
                    [d.get("category", "")[:200] for d in documents],
                    [d.get("keywords", "")[:1000] for d in documents],
                    [d.get("source_file", "")[:255] for d in documents],
                    [int(d.get("source_page") or 0) for d in documents],
                    [int(d.get("chunk_index") or 0) for d in documents],
                ]
                self._collection.insert(entities)
                self._collection.flush()
            except Exception as exc:  # noqa: BLE001
                logger.warning(f"Milvus 插入失败: {exc}")
        return ids

    async def search(
        self, query_vector: List[float], top_k: int = 5,
        threshold: float = 0.0,
    ) -> List[Dict[str, Any]]:
        if self._milvus_connected and self._collection:
            try:
                results = self._collection.search(
                    data=[query_vector],
                    anns_field="vector",
                    param={"metric_type": "COSINE", "params": {}},
                    limit=top_k,
                    output_fields=[
                        "question", "answer", "category", "keywords",
                        "source_file", "source_page", "chunk_index",
                    ],
                )
                out = []
                for hit in results[0]:
                    if hit.score < threshold:
                        continue
                    # 注意：pymilvus 的 Hit.get() 只接受 key，不接受默认值，
                    # 写成 entity.get("question", "") 会直接 TypeError 并静默回退本地库。
                    entity = hit.entity
                    out.append({
                        "question": entity.get("question") or "",
                        "answer": entity.get("answer") or "",
                        "category": entity.get("category") or "",
                        "keywords": entity.get("keywords") or "",
                        "source_file": entity.get("source_file") or "",
                        "source_page": int(entity.get("source_page") or 0),
                        "chunk_index": int(entity.get("chunk_index") or 0),
                        "score": round(float(hit.score), 4),
                    })
                return out
            except Exception as exc:  # noqa: BLE001
                logger.warning(f"Milvus 检索失败，回退本地: {exc}")
        return await self.local.search(query_vector, top_k, threshold)


vector_store = VectorStore()
