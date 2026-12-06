"""重建 Milvus 知识库集合（schema 变更后使用）。

背景：Milvus 集合的字段不可 ALTER，schema 加了 source_file / source_page /
chunk_index 之后必须 drop 重建，再重新灌入全部知识。

本脚本流程：
1. 迁移 MySQL 表结构（幂等）
2. drop 旧 Milvus 集合并按新 schema 重建
3. 从 MySQL 读取全部启用中的知识，重新转向量并灌入（保留来源字段）

注意：这是**破坏性操作**，会清空向量库。执行前确认 MySQL 里的知识是完整的。

用法：
    docker exec -w /app ecs-backend env PYTHONPATH=/app python scripts/rebuild_vector_store.py
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select  # noqa: E402

from app.core.database import AsyncSessionLocal  # noqa: E402
from app.models import KnowledgeItem  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402
from app.services.vector_store import vector_store  # noqa: E402
from app.utils.logger import logger  # noqa: E402


async def main() -> None:
    # 1) 先迁移表结构
    import migrate_knowledge_source  # noqa: E402
    await migrate_knowledge_source.main()

    # 2) 读出全部知识
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(KnowledgeItem).where(KnowledgeItem.enabled == 1)
            )
        ).scalars().all()

    if not rows:
        logger.warning("知识库为空，仅重建集合结构")
        await vector_store.reset()
        return

    documents = [
        {
            "question": r.question or "",
            "answer": r.answer or "",
            "category": r.category or "",
            "keywords": r.keywords or "",
            "source_file": r.source_file or "",
            "source_page": int(r.source_page or 0),
            "chunk_index": int(r.chunk_index or 0),
        }
        for r in rows
    ]
    logger.info(f"从 MySQL 读取 {len(documents)} 条知识")

    # 3) drop + 重建集合（按新 schema）
    await vector_store.reset()

    # 4) 重新转向量并灌入
    embedding = EmbeddingService()
    texts = [
        f"{d['question']} {d['answer']} {d['keywords']}" for d in documents
    ]
    vectors = await embedding.encode(texts)
    if len(vectors) != len(documents):
        raise RuntimeError(
            f"向量条数与文档条数不符：{len(vectors)} != {len(documents)}"
        )
    ids = await vector_store.insert(documents, vectors)

    # 5) 回写 vector_id（重建后 id 全变了）
    async with AsyncSessionLocal() as db:
        for row, vid in zip(rows, ids):
            obj = (
                await db.execute(
                    select(KnowledgeItem).where(KnowledgeItem.id == row.id)
                )
            ).scalar_one_or_none()
            if obj:
                obj.vector_id = vid
        await db.commit()

    logger.info(f"向量库重建完成：{len(ids)} 条，provider={embedding.provider}")


if __name__ == "__main__":
    asyncio.run(main())
