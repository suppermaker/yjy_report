import os
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from crypto_agent_domain.report.integrations import build_default_report_client_provider
from crypto_agent_domain.report.integrations.qa_index import COLLECTION_NAME, QA_INDEX_FILENAME
from crypto_agent_infra.storage.vector.base import CollectionConfig, VectorIndexType
from crypto_agent_infra.storage.vector.milvus_store import MilvusVectorStore


MILVUS_URI = os.getenv("REPORT_QA_MILVUS_LOCAL_URI") or (
    os.getenv("MILVUS_URI") if os.getenv("REPORT_QA_VECTOR_STORE_MODE", "local") == "server" else None
) or str(Path(__file__).resolve().parent / QA_INDEX_FILENAME)

MAX_EMBED_CHARS = int(os.getenv("REPORT_QA_MAX_EMBED_CHARS", "9000"))
_HEADER_RE = re.compile(r"^(#{1,6})\s+(.*)$")
_QID_PATTERN = re.compile(r"^Q\d{5}$")
_STD_CODE_RE = re.compile(
    r"\b([A-Z]{2,4})\s*/\s*([A-Z]{1,3})\s*([0-9]{2,5})(?:\s*[-—]\s*(\d{4}))?\b"
)


def _resolve_doc_dir() -> Path:
    doc_path = Path(__file__).resolve().parent / "docs"
    if doc_path.exists():
        return doc_path
    raise FileNotFoundError(f"未找到题库目录: {doc_path}")


def _looks_like_db_path(value: str) -> bool:
    if "://" in value:
        return False
    path = Path(value).expanduser()
    return path.suffix == ".db" or path.exists()


def _resolve_milvus_uri() -> str:
    if _looks_like_db_path(MILVUS_URI):
        return str(Path(MILVUS_URI).expanduser().resolve())
    return MILVUS_URI if "://" in MILVUS_URI else f"http://{MILVUS_URI}"


def _split_markdown_row(line: str) -> List[str]:
    text = line.strip()
    if not text.startswith("|"):
        return []
    if "|" not in text[1:]:
        return []
    return [cell.strip() for cell in text.strip("|").split("|")]


def _clean_cell(text: str) -> str:
    text = text.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _add_standard_aliases(text: str) -> str:
    """
    Normalize common standard codes in text by appending aliases, e.g.:
    GM/T0027 -> GM/T 0027, GM/T 0027-2014 (if year present).
    """
    if not text:
        return text

    aliases: List[str] = []

    def _add_alias(match: re.Match[str]) -> str:
        prefix = match.group(1)
        mid = match.group(2)
        code = match.group(3)
        year = match.group(4)
        compact = f"{prefix}/{mid}{code}"
        spaced = f"{prefix}/{mid} {code}"
        aliases.extend([compact, spaced])
        if year:
            aliases.append(f"{prefix}/{mid} {code}-{year}")
        return match.group(0)

    _STD_CODE_RE.sub(_add_alias, text)
    if not aliases:
        return text

    unique_aliases = []
    seen = set()
    for item in aliases:
        if item not in seen:
            seen.add(item)
            unique_aliases.append(item)
    return text + "\n标准别名: " + " ".join(unique_aliases)


def _safe_for_embed(text: str) -> str:
    if len(text) <= MAX_EMBED_CHARS:
        return text
    return text[:MAX_EMBED_CHARS]


def _split_text_by_length(text: str, max_chars: int) -> List[str]:
    if len(text) <= max_chars:
        return [text]

    parts: List[str] = []
    paragraphs = [p for p in text.split("\n\n") if p.strip()]
    buffer: List[str] = []
    buffer_len = 0

    def flush() -> None:
        nonlocal buffer, buffer_len
        if buffer:
            parts.append("\n\n".join(buffer).strip())
            buffer = []
            buffer_len = 0

    for para in paragraphs:
        if len(para) > max_chars:
            flush()
            for i in range(0, len(para), max_chars):
                parts.append(para[i : i + max_chars])
            continue

        next_len = buffer_len + len(para) + (2 if buffer else 0)
        if next_len > max_chars:
            flush()
        buffer.append(para)
        buffer_len += len(para) + (2 if buffer_len else 0)

    flush()
    return [p for p in parts if p.strip()]


def _split_markdown_by_headers(md: str) -> List[Dict[str, str]]:
    lines = md.splitlines()
    chunks: List[Tuple[List[str], Dict[str, str]]] = []
    current_lines: List[str] = []
    current_meta: Dict[str, str] = {"header1": "", "header2": ""}

    def flush() -> None:
        nonlocal current_lines
        text = "\n".join(current_lines).strip()
        if text:
            chunks.append((current_lines, dict(current_meta)))
        current_lines = []

    for line in lines:
        match = _HEADER_RE.match(line)
        if match:
            level = len(match.group(1))
            title = match.group(2).strip()
            flush()

            if level == 1:
                current_meta["header1"] = title
                current_meta["header2"] = ""
            elif level == 2:
                current_meta["header2"] = title

            current_lines.append(line)
        else:
            current_lines.append(line)

    flush()

    out: List[Dict[str, str]] = []
    for lines_part, meta in chunks:
        out.append(
            {
                "text": "\n".join(lines_part).strip(),
                "header1": meta.get("header1", ""),
                "header2": meta.get("header2", ""),
            }
        )
    return out


def _is_question_bank_file(file_path: Path) -> bool:
    return file_path.name.startswith("tableConvert.com_")


def _load_question_bank_file(
    file_path: Path,
    seen_qids: set[str],
) -> List[Dict[str, str]]:
    docs: List[Dict[str, str]] = []
    with file_path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\n")
            if not line.startswith("|"):
                continue
            if set(line.strip()) <= {"|", "-", " ", ":"}:
                continue

            cells = _split_markdown_row(line)
            if len(cells) < 7:
                continue

            qid = _clean_cell(cells[1]).upper()
            if not _QID_PATTERN.fullmatch(qid):
                continue
            if qid in seen_qids:
                continue

            seen_qids.add(qid)
            docs.append(
                {
                    "doc_type": "question",
                    "qid": qid,
                    "qtype": _clean_cell(cells[2]),
                    "question": _clean_cell(cells[3]),
                    "options": _clean_cell(cells[4]),
                    "answer": _clean_cell(cells[5]),
                    "explanation": _clean_cell("|".join(cells[6:])),
                    "title": qid,
                    "content": "",
                    "source": str(file_path),
                    "header1": "",
                    "header2": "",
                }
            )
    return docs


def _load_knowledge_file(file_path: Path) -> List[Dict[str, str]]:
    docs: List[Dict[str, str]] = []
    content = file_path.read_text(encoding="utf-8")
    chunks = _split_markdown_by_headers(content)

    for chunk in chunks:
        text = chunk.get("text", "").strip()
        if not text:
            continue
        title = " / ".join(
            [x for x in [chunk.get("header1"), chunk.get("header2")] if x]
        )
        if not title:
            title = file_path.stem

        for sub_text in _split_text_by_length(text, MAX_EMBED_CHARS):
            docs.append(
                {
                    "doc_type": "knowledge",
                    "qid": "",
                    "qtype": "规范知识",
                    "question": title,
                    "options": "",
                    "answer": "",
                    "explanation": "",
                    "title": title,
                    "content": sub_text,
                    "source": str(file_path),
                    "header1": chunk.get("header1", ""),
                    "header2": chunk.get("header2", ""),
                }
            )
    return docs


def _load_documents(doc_root: Path) -> List[Dict[str, str]]:
    documents: List[Dict[str, str]] = []
    seen_qids: set[str] = set()

    for file_path in sorted(doc_root.rglob("*.md")):
        if _is_question_bank_file(file_path):
            documents.extend(_load_question_bank_file(file_path, seen_qids))
            continue
        documents.extend(_load_knowledge_file(file_path))

    return documents


def _format_for_embedding(doc: Dict[str, str]) -> str:
    if doc.get("doc_type") == "question":
        parts = [
            f"题号: {doc['qid']}",
            f"题型: {doc['qtype']}",
            f"题目: {doc['question']}",
            f"选项: {doc['options']}",
            f"答案: {doc['answer']}",
        ]
        if doc["explanation"]:
            parts.append(f"解答: {doc['explanation']}")
        return _safe_for_embed(_add_standard_aliases("\n".join(parts)))

    parts = [
        f"标题: {doc.get('title', '')}",
        f"分类: 密码测评流程与标准规范",
        f"内容: {doc.get('content', '')}",
    ]
    return _safe_for_embed(_add_standard_aliases("\n".join(parts)))


def _build_insert_payload(
    docs: List[Dict[str, str]],
    embeddings: List[List[float]],
    offset: int,
) -> List[Dict[str, Any]]:
    payload: List[Dict[str, Any]] = []
    for i, (doc, vector) in enumerate(zip(docs, embeddings)):
        payload.append(
            {
                "vector": vector,
                "text": _format_for_embedding(doc),
                "doc_type": doc.get("doc_type", ""),
                "qid": doc.get("qid", ""),
                "qtype": doc.get("qtype", ""),
                "question": doc.get("question", ""),
                "options": doc.get("options", ""),
                "answer": doc.get("answer", ""),
                "explanation": doc.get("explanation", ""),
                "title": doc.get("title", ""),
                "content": doc.get("content", ""),
                "header1": doc.get("header1", ""),
                "header2": doc.get("header2", ""),
                "source": doc.get("source", ""),
                "chunk_id": offset + i,
            }
        )
    return payload


def main() -> None:
    docs_root = _resolve_doc_dir()
    documents = _load_documents(docs_root)
    if not documents:
        print("未找到可入库内容。")
        return

    local_mode = _looks_like_db_path(MILVUS_URI)
    milvus_uri = _resolve_milvus_uri()
    if local_mode:
        vector_store = MilvusVectorStore(uri=milvus_uri, db_name="default", user="", pwd="")
    else:
        vector_store = MilvusVectorStore(
            uri=milvus_uri,
            db_name=os.getenv("REPORT_QA_MILVUS_DB", "db_crypto_report"),
            user=os.getenv("REPORT_QA_MILVUS_USER", "user_crypto_report"),
            pwd=os.getenv("REPORT_QA_MILVUS_PWD", "xidianDBA"),
        )
    if os.getenv("REPORT_QA_DROP_OLD") == "1" and vector_store.collection_exists(
        COLLECTION_NAME
    ):
        vector_store.drop_collection(COLLECTION_NAME)
        print(f"已删除旧集合: {COLLECTION_NAME}")

    batch_size = int(os.getenv("REPORT_QA_BATCH_SIZE", "8"))
    total = len(documents)
    print(f"待入库文档数: {total}")

    embedding_model = build_default_report_client_provider().build_report_embedding_model()
    first_batch = documents[:batch_size]
    first_embeddings = embedding_model.embed_documents([_format_for_embedding(d) for d in first_batch])
    if not first_embeddings:
        raise RuntimeError("Embedding 返回为空，请检查 REPORT_EMBEDDING_BASE_URL / vLLM 服务。")

    dimension = len(first_embeddings[0])
    config = CollectionConfig(
        name=COLLECTION_NAME,
        dimension=dimension,
        index_type=(
            VectorIndexType.FLAT.value
            if local_mode
            else VectorIndexType.HNSW.value
        ),
    )
    vector_store.create_collection(config)

    payload = _build_insert_payload(first_batch, first_embeddings, 0)
    vector_store.insert(COLLECTION_NAME, payload)
    inserted = len(payload)
    print(f"已写入 {inserted}/{total}")

    for start in range(batch_size, total, batch_size):
        batch = documents[start : start + batch_size]
        embeddings = embedding_model.embed_documents([_format_for_embedding(d) for d in batch])
        if not embeddings:
            raise RuntimeError(f"Embedding 失败，批次起点: {start}")

        payload = _build_insert_payload(batch, embeddings, start)
        vector_store.insert(COLLECTION_NAME, payload)
        inserted += len(payload)
        print(f"已写入 {inserted}/{total}")

    stats = vector_store.get_collection_stats(COLLECTION_NAME)
    print(f"入库完成，行数: {stats.get('row_count')}")


if __name__ == "__main__":
    main()
