"""知识库条目模型。

来源溯源字段（source_file / source_page / chunk_index）用于文档上传场景：
- FAQ 手工条目这三个字段为空
- 上传 PDF/Word 切块后，每个片段记录来源文件名与页码，便于检索时引用出处
"""
from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.sql import func

from app.core.database import Base


class KnowledgeItem(Base):
    __tablename__ = "knowledge_items"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    category = Column(String(64), index=True, nullable=True)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    keywords = Column(Text, nullable=True)
    vector_id = Column(String(128), nullable=True)
    hit_count = Column(Integer, default=0)
    enabled = Column(Integer, default=1)

    # ---- 来源溯源（文档上传切块时写入，FAQ 为空）----
    source_file = Column(String(255), index=True, nullable=True)
    source_page = Column(Integer, nullable=True)
    chunk_index = Column(Integer, nullable=True)

    created_at = Column(DateTime, server_default=func.now())
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now())
