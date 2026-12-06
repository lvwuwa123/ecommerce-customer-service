"""知识库 API。

- 读：列表 / 检索（匿名可用，供对话链路使用）
- 写：单条追加、文档上传、删除 —— 全部需要后台坐席鉴权

设计要点：
- 上传文档会切成多个片段，每个片段记录 source_file / source_page / chunk_index，
  检索结果与生成回答都能引用出处。
- 单条追加会同步写回 knowledge_base/faqs.json，避免下次重灌向量库时丢失。
- 删除同时清理 MySQL 记录与 Milvus 向量，避免留下悬空向量污染检索。
"""
import asyncio
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import (
    APIRouter, Depends, File, Form, HTTPException, Query, UploadFile,
)
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import require_staff
from app.core.database import AsyncSessionLocal
from app.models import KnowledgeItem
from app.services.document_service import (
    DocumentParseError, build_keywords, make_question, parse_document,
)
from app.services.rag_service import RAGService
from app.utils.logger import logger

router = APIRouter()
rag_service = RAGService()

# 单个文档大小上限 10 MB
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
# 单个文档最多切出的片段数，防止误传超大文件打爆向量库
MAX_CHUNKS = 500

# 写操作需要后台鉴权；读接口保持匿名（对话链路要用）
write_router = APIRouter(dependencies=[Depends(require_staff)])

# json 备份写锁，避免并发 add 把文件写坏
_json_lock = asyncio.Lock()


class KnowledgeItemSchema(BaseModel):
    id: int
    category: str | None = None
    question: str
    answer: str
    keywords: str | None = None
    hit_count: int = 0
    enabled: int = 1
    source_file: str | None = None
    source_page: int | None = None
    chunk_index: int | None = None

    model_config = {"from_attributes": True}


class KnowledgeCreate(BaseModel):
    category: str | None = None
    question: str = Field(..., min_length=1, max_length=1000)
    answer: str = Field(..., min_length=1, max_length=4000)
    keywords: str | None = None


def _find_faq_file() -> Optional[Path]:
    """定位 knowledge_base/faqs.json（可能只读，找不到返回 None）。"""
    candidates = []
    env_path = os.getenv("KNOWLEDGE_BASE_FILE")
    if env_path:
        candidates.append(Path(env_path))
    candidates += [
        Path("/app/knowledge_base/faqs.json"),
        Path(__file__).resolve().parents[3] / "knowledge_base" / "faqs.json",
        Path.cwd() / "knowledge_base" / "faqs.json",
        Path.cwd().parent / "knowledge_base" / "faqs.json",
    ]
    for path in candidates:
        if path.is_file():
            return path
    return None


async def _append_to_faq_json(entry: Dict[str, Any]) -> bool:
    """把单条知识追加进 faqs.json 备份，成功返回 True。

    失败不阻塞主流程（知识已入库），只记 warning——因为容器里该目录可能是只读挂载。
    """
    path = _find_faq_file()
    if path is None:
        logger.warning("未找到 knowledge_base/faqs.json，跳过 json 备份写入")
        return False
    async with _json_lock:
        try:
            with open(path, "r", encoding="utf-8") as f:
                items = json.load(f)
            if not isinstance(items, list):
                raise ValueError("faqs.json 顶层不是数组")
            # 去重：同 question 已存在则不重复追加
            if any(it.get("question") == entry["question"] for it in items):
                return True
            items.append(entry)
            tmp = path.with_suffix(".json.tmp")
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(items, f, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
            return True
        except Exception as exc:  # noqa: BLE001
            logger.warning(f"写入 faqs.json 备份失败（知识已入库，不影响检索）: {exc}")
            return False


def _item_dict(item: KnowledgeItem) -> Dict[str, Any]:
    """ORM → dict（避免 commit 后访问过期属性触发异步懒加载）。"""
    return {
        "id": item.id,
        "category": item.category,
        "question": item.question,
        "answer": item.answer,
        "keywords": item.keywords,
        "hit_count": item.hit_count or 0,
        "enabled": item.enabled if item.enabled is not None else 1,
        "source_file": item.source_file,
        "source_page": item.source_page,
        "chunk_index": item.chunk_index,
    }


# ---------------- 读接口（匿名）----------------

@router.get("/list", summary="知识库列表")
async def list_knowledge(
    limit: int = Query(default=50, le=200),
    offset: int = Query(default=0, ge=0),
    category: Optional[str] = Query(default=None, description="按分类过滤"),
    source_file: Optional[str] = Query(default=None, description="按来源文件名过滤"),
):
    async with AsyncSessionLocal() as db:
        stmt = select(KnowledgeItem)
        if category:
            stmt = stmt.where(KnowledgeItem.category == category)
        if source_file:
            stmt = stmt.where(KnowledgeItem.source_file == source_file)
        stmt = stmt.order_by(KnowledgeItem.id).offset(offset).limit(limit)
        result = await db.execute(stmt)
        items = result.scalars().all()
        return [_item_dict(i) for i in items]


@router.get("/files", summary="已上传的文档列表")
async def list_files():
    """按来源文件名聚合，方便前端展示"已上传文档"。"""
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            select(KnowledgeItem)
            .where(KnowledgeItem.source_file.is_not(None))
            .order_by(KnowledgeItem.id)
        )
        items = result.scalars().all()

    grouped: Dict[str, Dict[str, Any]] = {}
    for item in items:
        name = item.source_file
        if not name:
            continue
        entry = grouped.setdefault(name, {
            "source_file": name,
            "category": item.category,
            "chunk_count": 0,
            "pages": set(),
        })
        entry["chunk_count"] += 1
        if item.source_page:
            entry["pages"].add(int(item.source_page))

    return [
        {
            "source_file": v["source_file"],
            "category": v["category"],
            "chunk_count": v["chunk_count"],
            "page_count": len(v["pages"]),
        }
        for v in grouped.values()
    ]


@router.post("/search", summary="知识库检索")
async def search_knowledge(
    query: str = Query(..., description="检索问题"),
    top_k: int = Query(default=5, ge=1, le=20, description="返回条数"),
):
    results = await rag_service.retrieve(query, top_k=top_k)
    # 附上可读的来源标签，前端直接展示
    for r in results:
        r["source"] = rag_service._source_label(r)
    return {"query": query, "results": results, "total": len(results)}


# ---------------- 写接口（需后台鉴权）----------------

@write_router.post("/add", summary="添加知识")
async def add_knowledge(req: KnowledgeCreate):
    item_data = req.model_dump()
    vector_id = await rag_service.add_document(item_data)

    async with AsyncSessionLocal() as db:
        item = KnowledgeItem(**item_data, vector_id=vector_id)
        db.add(item)
        await db.commit()
        await db.refresh(item)
        payload = _item_dict(item)

    # 同步写回 json 备份，避免下次重灌向量库时丢失这条
    backed_up = await _append_to_faq_json({
        "category": req.category or "",
        "question": req.question,
        "answer": req.answer,
        "keywords": req.keywords or "",
    })
    payload["json_backed_up"] = backed_up
    logger.info(f"新增知识：{req.question[:40]}（json 备份={backed_up}）")
    return payload


@write_router.post("/upload", summary="上传文档（PDF/Word）")
async def upload_document(
    file: UploadFile = File(..., description="PDF 或 .docx 文件"),
    category: str = Form(default="文档知识", description="知识分类"),
    window: int = Form(default=500, ge=50, le=2000, description="切块窗口字数"),
    overlap: int = Form(default=80, ge=0, le=500, description="切块重叠字数"),
    replace: bool = Form(default=False, description="同名文档已存在时是否覆盖"),
):
    filename = (file.filename or "").strip()
    if not filename:
        raise HTTPException(status_code=400, detail="缺少文件名")

    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="文件内容为空")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status_code=413,
            detail=f"文件过大：{len(data) / 1024 / 1024:.1f} MB，上限 10 MB",
        )
    if overlap >= window:
        raise HTTPException(status_code=400, detail="重叠字数必须小于窗口字数")
    if overlap > window // 2:
        raise HTTPException(
            status_code=400,
            detail=f"重叠字数 {overlap} 过大（窗口 {window}），建议不超过窗口的一半",
        )

    # 同名文档处理
    async with AsyncSessionLocal() as db:
        existing = (
            await db.execute(
                select(KnowledgeItem).where(KnowledgeItem.source_file == filename)
            )
        ).scalars().all()
        if existing and not replace:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"文档「{filename}」已存在（{len(existing)} 个片段），"
                    "如需覆盖请勾选 replace"
                ),
            )

    # 解析 + 切块
    try:
        chunks = parse_document(filename, data, window=window, overlap=overlap)
    except DocumentParseError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        logger.error(f"文档解析异常 {filename}: {exc}")
        raise HTTPException(status_code=400, detail=f"文档解析失败：{exc}") from exc

    if len(chunks) > MAX_CHUNKS:
        raise HTTPException(
            status_code=400,
            detail=f"文档切出 {len(chunks)} 个片段，超过上限 {MAX_CHUNKS}，请调大窗口或拆分文档",
        )

    # 覆盖模式：先删旧片段（MySQL + Milvus 两侧）
    replaced = 0
    if existing and replace:
        replaced = await _delete_items(existing)

    documents = [
        {
            "category": category,
            "question": make_question(filename, ch),
            "answer": ch.content,
            "keywords": build_keywords(ch.content),
            "source_file": filename,
            "source_page": ch.page,
            "chunk_index": ch.index,
        }
        for ch in chunks
    ]

    try:
        vector_ids = await rag_service.add_documents(documents)
    except Exception as exc:  # noqa: BLE001
        logger.error(f"文档向量化失败 {filename}: {exc}")
        raise HTTPException(status_code=500, detail=f"向量化失败：{exc}") from exc

    created: List[Dict[str, Any]] = []
    async with AsyncSessionLocal() as db:
        for doc, vid in zip(documents, vector_ids):
            item = KnowledgeItem(**doc, vector_id=vid)
            db.add(item)
            created.append(item)
        await db.commit()
        for item in created:
            await db.refresh(item)
        payload = [_item_dict(i) for i in created]

    pages = sorted({c.page for c in chunks})
    logger.info(
        f"文档上传完成：{filename}，{len(chunks)} 个片段，"
        f"页码 {pages[0]}~{pages[-1]}"
    )
    return {
        "success": True,
        "source_file": filename,
        "category": category,
        "chunk_count": len(payload),
        "page_count": len(pages),
        "replaced_chunks": replaced,
        "chunks": payload,
    }


async def _delete_items(items: List[KnowledgeItem]) -> int:
    """删除知识条目：同时清 MySQL 记录与 Milvus 向量。"""
    vector_ids = [i.vector_id for i in items if i.vector_id]
    ids = [i.id for i in items]

    if vector_ids:
        try:
            await rag_service.delete_vectors(vector_ids)
        except Exception as exc:  # noqa: BLE001
            # 向量删除失败也要继续删 MySQL，否则永远无法清理
            logger.warning(f"删除向量失败（继续删除 MySQL 记录）: {exc}")

    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(select(KnowledgeItem).where(KnowledgeItem.id.in_(ids)))
        ).scalars().all()
        for row in rows:
            await db.delete(row)
        await db.commit()
    return len(ids)


@write_router.delete("/file/{filename}", summary="删除整份文档的所有片段")
async def delete_file(filename: str):
    async with AsyncSessionLocal() as db:
        items = (
            await db.execute(
                select(KnowledgeItem).where(KnowledgeItem.source_file == filename)
            )
        ).scalars().all()
        if not items:
            raise HTTPException(status_code=404, detail=f"未找到文档「{filename}」")

    deleted = await _delete_items(items)
    logger.info(f"删除文档 {filename} 的 {deleted} 个片段")
    return {"success": True, "source_file": filename, "deleted": deleted}


# 注意：本路由必须注册在 /file/{filename} 之后，
# 否则 /file/xxx 会被当成 item_id="file" 匹配进来。
@write_router.delete("/{item_id}", summary="删除知识条目")
async def delete_knowledge(item_id: int):
    async with AsyncSessionLocal() as db:
        item = (
            await db.execute(
                select(KnowledgeItem).where(KnowledgeItem.id == item_id)
            )
        ).scalar_one_or_none()
        if item is None:
            raise HTTPException(status_code=404, detail="知识条目不存在")
        snapshot = _item_dict(item)

    deleted = await _delete_items([item])
    logger.info(f"删除知识条目 id={item_id}：{snapshot['question'][:40]}")
    return {"success": True, "id": item_id, "deleted": deleted}
