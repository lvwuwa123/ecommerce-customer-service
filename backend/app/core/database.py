"""数据库连接与会话管理（SQLAlchemy 2.0 async）。

支持两种模式：
- MySQL（Docker 生产模式）：mysql+aiomysql，带连接池
- SQLite（零 Docker 本地模式）：sqlite+aiosqlite，自动建库建目录
"""
from pathlib import Path
from typing import AsyncGenerator

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

from app.core.config import settings

_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_IS_SQLITE = settings.DATABASE_URL.startswith("sqlite")


def _build_engine():
    url = settings.DATABASE_URL
    kwargs = {"echo": settings.DEBUG}

    if _IS_SQLITE:
        # SQLite 相对路径统一锚定到项目根目录，避免受启动时的 cwd 影响
        raw = url.split("///", 1)[-1]
        path = Path(raw)
        if not path.is_absolute():
            path = _PROJECT_ROOT / path
        path.parent.mkdir(parents=True, exist_ok=True)
        url = f"sqlite+aiosqlite:///{path.as_posix()}"
        # SQLite 不支持 MySQL 那套连接池参数，传了会直接 TypeError
        kwargs.update({"connect_args": {"check_same_thread": False}})
    else:
        kwargs.update({"pool_pre_ping": True, "pool_size": 10, "max_overflow": 20})

    return create_async_engine(url, **kwargs)


engine = _build_engine()

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


async def init_db() -> None:
    """建表。模型需在此处已导入才可注册到 metadata。"""
    from app.models import (  # noqa: F401
        user, session, message, intent, knowledge, order, product, ticket,
    )

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
