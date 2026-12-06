"""Embedding 服务。

- local：零依赖的确定性哈希向量（default，无需任何 key，保证开箱即用）
- zhipu：调用智谱 embedding-3（与 LLM 共用同一个 ZHIPU_API_KEY）

注意维度：智谱 embedding-3 默认返回 2048 维，必须显式传 dimensions 才能与
EMBEDDING_DIM（及 Milvus 集合维度）对齐，否则插入/检索会直接维度不匹配。
"""
import hashlib
import math
from typing import List

import httpx

from app.core.config import settings
from app.utils.logger import logger

# 智谱 embeddings 接口单次 input 上限，保守取 32 条一批
ZHIPU_BATCH_SIZE = 32


class EmbeddingService:
    def __init__(self):
        self.provider = settings.EMBEDDING_PROVIDER
        self.model = settings.EMBEDDING_MODEL
        self.dim = settings.EMBEDDING_DIM

    async def encode(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        if self.provider != "zhipu":
            return self._encode_local(texts)
        if not settings.llm_configured:
            logger.warning("未配置 ZHIPU_API_KEY，Embedding 回退到本地哈希向量")
            return self._encode_local(texts)
        try:
            return await self._encode_zhipu(texts)
        except Exception as exc:  # noqa: BLE001
            # 整体回落：不能只回落一部分，否则同一集合里会混入两种向量空间
            logger.error(f"智谱 Embedding 失败，整体回退到本地哈希向量: {exc}")
            return self._encode_local(texts)

    def _encode_local(self, texts: List[str]) -> List[List[float]]:
        """基于字符 n-gram 哈希的确定性向量，语义弱但完全离线可用。"""
        vectors: List[List[float]] = []
        for text in texts:
            vec = [0.0] * self.dim
            normalized = "".join(ch for ch in text.lower() if not ch.isspace())
            grams = [normalized[i:i + 2] for i in range(len(normalized) - 1)] or [normalized]
            for gram in grams:
                digest = hashlib.md5(gram.encode("utf-8")).digest()
                idx = int.from_bytes(digest[:4], "big") % self.dim
                vec[idx] += 1.0
            norm = math.sqrt(sum(v * v for v in vec)) or 1.0
            vectors.append([v / norm for v in vec])
        return vectors

    async def _encode_zhipu(self, texts: List[str]) -> List[List[float]]:
        vectors: List[List[float]] = []
        async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT) as client:
            for start in range(0, len(texts), ZHIPU_BATCH_SIZE):
                batch = texts[start:start + ZHIPU_BATCH_SIZE]
                response = await client.post(
                    f"{settings.LLM_API_BASE.rstrip('/')}/embeddings",
                    headers={
                        "Authorization": f"Bearer {settings.llm_api_key}",
                        "Content-Type": "application/json",
                    },
                    # dimensions 必传：默认 2048 维会与集合维度冲突
                    json={
                        "model": self.model,
                        "input": batch,
                        "dimensions": self.dim,
                    },
                )
                response.raise_for_status()
                data = response.json()
                items = sorted(data["data"], key=lambda x: x.get("index", 0))
                if len(items) != len(batch):
                    raise ValueError(
                        f"智谱 Embedding 返回条数不符：请求 {len(batch)}，返回 {len(items)}"
                    )
                for item in items:
                    vec = item["embedding"]
                    if len(vec) != self.dim:
                        raise ValueError(
                            f"智谱 Embedding 维度不符：期望 {self.dim}，返回 {len(vec)}"
                        )
                    vectors.append(vec)
        return vectors

    async def encode_one(self, text: str) -> List[float]:
        return (await self.encode([text]))[0]
