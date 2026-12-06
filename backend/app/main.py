"""FastAPI 应用入口。"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api.v1 import agent, analytics, chat, console, intent, knowledge, order, product
from app.core.config import settings
from app.core.database import AsyncSessionLocal, init_db
from app.models import KnowledgeItem
from app.services.embedding_service import EmbeddingService
from app.services.vector_store import vector_store
from app.utils.logger import configure_root_logging, logger

configure_root_logging()


async def _warmup_vector_store() -> None:
    """把数据库中的 FAQ 灌入进程内向量库，让零 Docker 模式也能走向量检索。

    Milvus 已连接时不预热（由 import_knowledge.py 负责维护远端集合），
    避免每次重启都覆盖用户在 Milvus 中新增的文档。
    """
    if not vector_store.using_local:
        logger.info("Milvus 已连接，跳过本地向量库预热")
        return
    try:
        async with AsyncSessionLocal() as db:
            rows = (
                await db.execute(
                    select(KnowledgeItem).where(KnowledgeItem.enabled == 1)
                )
            ).scalars().all()
        if not rows:
            logger.warning("知识库为空，跳过向量库预热")
            return

        documents = [
            {
                "question": row.question or "",
                "answer": row.answer or "",
                "category": row.category or "",
                "keywords": row.keywords or "",
            }
            for row in rows
        ]
        texts = [
            f"{d['question']} {d['answer']} {d['keywords']}" for d in documents
        ]
        vectors = await EmbeddingService().encode(texts)
        await vector_store.reset()
        await vector_store.insert(documents, vectors)
        logger.info(f"向量库预热完成：{len(documents)} 条知识")
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"向量库预热失败（将使用关键词检索兜底）: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("应用启动中...")
    try:
        await init_db()
        logger.info("数据库初始化完成")
        await _warmup_vector_store()
    except Exception as exc:  # noqa: BLE001
        logger.warning(f"数据库初始化失败（将以降级模式运行）: {exc}")
    logger.info("应用启动完成")
    yield
    logger.info("应用关闭中...")


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="电商智能客服系统 API - LLM + RAG + NLU + ReAct Agent",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat.router, prefix="/api/v1/chat", tags=["对话服务"])
app.include_router(intent.router, prefix="/api/v1/intent", tags=["意图识别"])
app.include_router(agent.router, prefix="/api/v1/agent", tags=["Agent 服务"])
app.include_router(knowledge.router, prefix="/api/v1/knowledge", tags=["知识库"])
app.include_router(order.router, prefix="/api/v1/order", tags=["订单服务"])
app.include_router(product.router, prefix="/api/v1/product", tags=["商品服务"])
app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["数据分析"])
app.include_router(console.router, prefix="/api/v1/console", tags=["人工坐席"])


@app.get("/", summary="根路径")
async def root():
    return {
        "message": "电商智能客服系统 API",
        "version": settings.VERSION,
        "docs": "/docs",
    }


@app.get("/health", summary="健康检查")
async def health_check():
    return {"status": "healthy", "service": "ecommerce-customer-service"}
