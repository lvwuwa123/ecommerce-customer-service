"""Embedding 服务。

- local：零依赖的确定性哈希向量（default，无需任何 key，保证开箱即用）
- zhipu：调用智谱 embedding-3（与 LLM 共用同一个 ZHIPU_API_KEY）
"""
import hashlib
import math
from typing import List

import httpx

from app.core.config import settings
from app.utils.logger import logger


class EmbeddingService:
    def __init__(self):
        self.provider = settings.EMBEDDING_PROVIDER
        self.model = settings.EMBEDDING_MODEL
        self.dim = settings.EMBEDDING_DIM

    async def encode(self, texts: List[str]) -> List[List[float]]:
        if self.provider == "zhipu":
            return await self._encode_zhipu(texts)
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
        if not settings.llm_configured:
            return self._encode_local(texts)
        try:
            async with httpx.AsyncClient(timeout=settings.LLM_TIMEOUT) as client:
                response = await client.post(
                    f"{settings.LLM_API_BASE.rstrip('/')}/embeddings",
                    headers={
                        "Authorization": f"Bearer {settings.llm_api_key}",
                        "Content-Type": "application/json",
                    },
                    json={"model": self.model, "input": texts},
                )
                response.raise_for_status()
                data = response.json()
                return [item["embedding"] for item in sorted(
                    data["data"], key=lambda x: x.get("index", 0)
                )]
        except Exception as exc:  # noqa: BLE001
            logger.error(f"智谱 Embedding 失败，回退到本地: {exc}")
            return self._encode_local(texts)

    async def encode_one(self, text: str) -> List[float]:
        return (await self.encode([text]))[0]
