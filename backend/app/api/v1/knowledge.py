"""知识库 API。"""
from typing import List

from fastapi import APIRouter, Query
from pydantic import BaseModel
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import KnowledgeItem
from app.services.rag_service import RAGService

router = APIRouter()
rag_service = RAGService()


class KnowledgeItemSchema(BaseModel):
    id: int
    category: str | None = None
    question: str
    answer: str
    keywords: str | None = None
    hit_count: int = 0

    model_config = {"from_attributes": True}


class KnowledgeCreate(BaseModel):
    category: str | None = None
    question: str
    answer: str
    keywords: str | None = None


@router.get("/list", summary="知识库列表")
async def list_knowledge(limit: int = Query(default=50, le=200)):
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(KnowledgeItem).order_by(KnowledgeItem.id).limit(limit)
        )
        items = result.scalars().all()
        return [
            KnowledgeItemSchema.model_validate(i).model_dump() for i in items
        ]


@router.post("/add", summary="添加知识")
async def add_knowledge(req: KnowledgeCreate):
    item_data = req.model_dump()
    vector_id = await rag_service.add_document(item_data)
    async with AsyncSessionLocal() as db:
        item = KnowledgeItem(**item_data, vector_id=vector_id)
        db.add(item)
        await db.commit()
        await db.refresh(item)
        return KnowledgeItemSchema.model_validate(item).model_dump()


@router.post("/search", summary="知识库检索")
async def search_knowledge(
    query: str = Query(..., description="检索问题"),
    top_k: int = Query(default=5, ge=1, le=20, description="返回条数"),
):
    results = await rag_service.retrieve(query, top_k=top_k)
    return {"query": query, "results": results, "total": len(results)}
