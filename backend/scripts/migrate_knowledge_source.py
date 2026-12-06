"""知识库表结构迁移：新增来源溯源字段。

背景：文档上传功能需要记录每个知识片段的来源文件名与页码，
而 `Base.metadata.create_all` 只会建新表、不会给已存在的表加字段，
因此必须显式 ALTER TABLE。

用法：
    docker exec -w /app ecs-backend env PYTHONPATH=/app python scripts/migrate_knowledge_source.py

幂等：字段已存在时跳过，可重复执行。
"""
import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import text  # noqa: E402

from app.core.database import engine  # noqa: E402
from app.utils.logger import logger  # noqa: E402

# (字段名, DDL 类型)
NEW_COLUMNS = [
    ("source_file", "VARCHAR(255) NULL"),
    ("source_page", "INT NULL"),
    ("chunk_index", "INT NULL"),
]


async def _existing_columns(conn) -> set:
    """读取当前表已有字段名，兼容 MySQL 与 SQLite。"""
    dialect = conn.engine.dialect.name
    if dialect == "mysql":
        rows = await conn.execute(text("SHOW COLUMNS FROM knowledge_items"))
        return {row[0] for row in rows}
    rows = await conn.execute(text("PRAGMA table_info(knowledge_items)"))
    return {row[1] for row in rows}


async def main() -> None:
    async with engine.begin() as conn:
        # 表可能还不存在（全新环境），此时 create_all 会处理
        try:
            existing = await _existing_columns(conn)
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"读取表结构失败（可能是全新环境，将由 create_all 建表）: {exc}")
            return

        for name, ddl in NEW_COLUMNS:
            if name in existing:
                logger.info(f"字段 {name} 已存在，跳过")
                continue
            await conn.execute(
                text(f"ALTER TABLE knowledge_items ADD COLUMN {name} {ddl}")
            )
            logger.info(f"已新增字段 {name}")

        # source_file 需要索引，供按文档聚合查询
        try:
            await conn.execute(
                text(
                    "CREATE INDEX ix_knowledge_items_source_file "
                    "ON knowledge_items (source_file)"
                )
            )
            logger.info("已创建 source_file 索引")
        except Exception as exc:  # noqa: BLE001
            logger.info(f"source_file 索引已存在或无需创建: {exc}")

    logger.info("知识库表迁移完成")


if __name__ == "__main__":
    asyncio.run(main())
