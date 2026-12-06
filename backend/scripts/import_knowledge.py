"""导入知识库 JSON 到 MySQL 并同步向量化到 Milvus。

用法：
    python scripts/import_knowledge.py --file ../knowledge_base/faqs.json
"""
import argparse
import asyncio
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402
from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models import KnowledgeItem  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.vector_store import vector_store  # noqa: E402
from app.utils.logger import logger  # noqa: E402


async def run(file_path: Path, rebuild: bool = True) -> None:
    with open(file_path, "r", encoding="utf-8") as f:
        items = json.load(f)

    embedding = EmbeddingService()
    if rebuild:
        await vector_store.reset()

    texts = [f"{it['question']} {it.get('answer', '')} {it.get('keywords', '')}" for it in items]
    vectors = await embedding.encode(texts) if texts else []
    ids = await vector_store.insert(items, vectors)

    async with AsyncSessionLocal() as db:
        for idx, item in enumerate(items):
            result = await db.execute(
                select(KnowledgeItem).where(KnowledgeItem.question == item["question"])
            )
            existing = result.scalar_one_or_none()
            if existing:
                existing.vector_id = ids[idx] if ids else None
            else:
                db.add(KnowledgeItem(
                    category=item.get("category"),
                    question=item["question"],
                    answer=item["answer"],
                    keywords=item.get("keywords"),
                    vector_id=ids[idx] if ids else None,
                ))
        await db.commit()

    logger.info(f"知识库导入完成，共 {len(items)} 条")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", default="../knowledge_base/faqs.json")
    parser.add_argument("--no-rebuild", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(Path(args.file), rebuild=not args.no_rebuild))
