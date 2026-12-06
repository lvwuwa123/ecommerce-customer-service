"""文档解析与切块服务。

把上传的 PDF / Word 文档转成可入库的知识片段，每个片段保留来源文件名与页码，
使检索结果能够引用出处。

切块策略：固定窗口 + 重叠（默认窗口 500 字、重叠 80 字）。
窗口边界优先落在句末标点（。！？；）上，避免把一句话从中间截断；
找不到标点时才按字数硬切。
"""
import io
import re
from dataclasses import dataclass
from typing import List, Optional

from app.utils.logger import logger

# 句末标点，优先在这些位置断开
_SENTENCE_END = "。！？；!?;\n"
# 允许的扩展名
SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".doc"}


class DocumentParseError(ValueError):
    """文档无法解析（格式不支持、加密、损坏、无文本内容等）。"""


@dataclass
class TextBlock:
    """一段带页码的原始文本。"""
    text: str
    page: int


@dataclass
class Chunk:
    """切好的知识片段。"""
    content: str
    page: int
    index: int


def _normalize(text: str) -> str:
    """压缩空白但保留段落换行，便于切块时识别句界。"""
    text = text.replace("\u3000", " ").replace("\xa0", " ")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def extract_pdf(data: bytes) -> List[TextBlock]:
    """从 PDF 抽取文本，逐页保留页码（从 1 开始）。"""
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover
        raise DocumentParseError("缺少 pypdf 依赖，无法解析 PDF") from exc

    try:
        reader = PdfReader(io.BytesIO(data))
        if reader.is_encrypted:
            raise DocumentParseError("PDF 已加密，请先解除密码保护后再上传")
        blocks: List[TextBlock] = []
        for i, page in enumerate(reader.pages, start=1):
            try:
                raw = page.extract_text() or ""
            except Exception as exc:  # noqa: BLE001
                logger.warning(f"PDF 第 {i} 页抽取失败，已跳过: {exc}")
                continue
            text = _normalize(raw)
            if text:
                blocks.append(TextBlock(text=text, page=i))
    except DocumentParseError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise DocumentParseError(f"PDF 解析失败：{exc}") from exc

    if not blocks:
        raise DocumentParseError(
            "PDF 中没有可抽取的文本（可能是纯图片扫描件，需要先做 OCR）"
        )
    return blocks


def extract_docx(data: bytes) -> List[TextBlock]:
    """从 Word（.docx）抽取文本。

    Word 没有页码概念：遇到分页符/分节符时页码 +1，否则统一记为第 1 页。
    """
    try:
        from docx import Document
    except ImportError as exc:  # pragma: no cover
        raise DocumentParseError("缺少 python-docx 依赖，无法解析 Word") from exc

    try:
        doc = Document(io.BytesIO(data))
    except Exception as exc:  # noqa: BLE001
        raise DocumentParseError(f"Word 解析失败：{exc}") from exc

    parts: List[str] = []
    page = 1
    page_breaks: List[int] = []

    for para in doc.paragraphs:
        text = para.text.strip()
        if text:
            parts.append(text)
        # 段内分页符
        if para._element.xml.find("w:br") != -1 and 'w:type="page"' in para._element.xml:
            page += 1
            page_breaks.append(len(parts))

    # 表格内容也要抽出来，Word 表格里常放参数表
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))

    if not parts:
        raise DocumentParseError("Word 文档中没有可抽取的文本内容")

    # 按分页符位置切分成多个 block
    blocks: List[TextBlock] = []
    start = 0
    for idx, brk in enumerate(page_breaks):
        seg = "\n".join(parts[start:brk]).strip()
        if seg:
            blocks.append(TextBlock(text=_normalize(seg), page=idx + 1))
        start = brk
    tail = "\n".join(parts[start:]).strip()
    if tail:
        blocks.append(TextBlock(text=_normalize(tail), page=len(page_breaks) + 1))

    return blocks


def extract_blocks(filename: str, data: bytes) -> List[TextBlock]:
    """按扩展名分派解析器。"""
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in SUPPORTED_EXTENSIONS:
        raise DocumentParseError(
            f"不支持的文件类型 {ext or '（无扩展名）'}，仅支持 PDF 与 Word（.docx）"
        )
    if ext == ".pdf":
        return extract_pdf(data)
    if ext == ".doc":
        # python-docx 读不了旧版二进制 .doc
        raise DocumentParseError(
            "不支持旧版 .doc 格式，请用 Word 另存为 .docx 后再上传"
        )
    return extract_docx(data)


def _find_break_point(text: str, start: int, end: int, min_tail: int) -> int:
    """在 [start, end) 区间内找最佳断点。

    优先落在句末标点；找不到则返回 end（硬切）。
    min_tail：断点后至少保留多少字，避免切出极短碎片。
    """
    for i in range(end - 1, start + min_tail, -1):
        if text[i] in _SENTENCE_END:
            return i + 1
    return end


def chunk_blocks(
    blocks: List[TextBlock],
    window: int = 500,
    overlap: int = 80,
) -> List[Chunk]:
    """固定窗口 + 重叠切块。

    每个 block（页）独立切块，保证 chunk 的页码准确。
    """
    if window < 50:
        raise ValueError("窗口过小，建议 >= 50")
    if overlap < 0 or overlap >= window:
        raise ValueError("overlap 必须 >= 0 且小于 window")
    # 重叠比例过高会让片段数爆炸（window=100/overlap=99 实测切出 490 片），
    # 步长至少要有窗口的 1/5
    if overlap > window // 2:
        raise ValueError(
            f"重叠字数 {overlap} 过大（窗口 {window}），建议不超过窗口的一半"
        )

    chunks: List[Chunk] = []
    global_index = 0
    step = window - overlap

    for block in blocks:
        text = block.text
        pos = 0
        while pos < len(text):
            end = min(pos + window, len(text))
            if end < len(text):
                # 末段太短就并入当前块，避免碎片
                if len(text) - end < overlap:
                    end = len(text)
                else:
                    end = _find_break_point(text, pos, end, min_tail=overlap)
            content = text[pos:end].strip()
            if content:
                chunks.append(Chunk(content=content, page=block.page, index=global_index))
                global_index += 1
            if end >= len(text):
                break
            pos = max(pos + step, end - overlap)

    return chunks


def parse_document(
    filename: str,
    data: bytes,
    window: int = 500,
    overlap: int = 80,
) -> List[Chunk]:
    """解析 + 切块一步到位。"""
    blocks = extract_blocks(filename, data)
    chunks = chunk_blocks(blocks, window=window, overlap=overlap)
    if not chunks:
        raise DocumentParseError("文档切块结果为空")
    logger.info(
        f"文档解析完成：{filename}，{len(blocks)} 页/段 → {len(chunks)} 个片段"
    )
    return chunks


def make_question(filename: str, chunk: Chunk) -> str:
    """为文档片段生成 question 字段。

    知识表的 question 是 NOT NULL，这里用「文件名 · 第 N 页」作为可读标题，
    检索命中时前端展示的就是它。
    """
    return f"{filename} · 第 {chunk.page} 页 · 片段 {chunk.index + 1}"


def build_keywords(content: str, limit: int = 8) -> Optional[str]:
    """抽取片段中的关键词（供 MySQL 关键词兜底使用）。

    简单实现：取片段内长度 >=2 的连续中文/英文数字片段，按出现频次取前 N。
    """
    words = re.findall(r"[A-Za-z0-9]{2,}|[\u4e00-\u9fa5]{2,4}", content)
    if not words:
        return None
    freq: dict = {}
    for w in words:
        freq[w] = freq.get(w, 0) + 1
    top = sorted(freq.items(), key=lambda kv: (-kv[1], kv[0]))[:limit]
    return " ".join(w for w, _ in top)
