import logging
import math
import os
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from crypto_agent_infra.storage.vector.milvus_store import MilvusVectorStore
from crypto_agent_domain.report.integrations import build_default_report_client_provider
from crypto_agent_domain.report.integrations.qa_index import COLLECTION_NAME, QA_INDEX_FILENAME

logger = logging.getLogger(__name__)


_QA_ROOT = Path(__file__).resolve().parents[1]


def _find_repo_root(start: Path) -> Path:
    for parent in (start, *start.parents):
        if (parent / "scripts" / "data_pipelines").exists():
            return parent
    return start.parents[-1]


_REPO_ROOT = _find_repo_root(_QA_ROOT)
_PIPELINE_LOCAL_URI = (
    _REPO_ROOT / "scripts" / "data_pipelines" / "report_qa" / QA_INDEX_FILENAME
)

_VECTOR_STORE: Optional[MilvusVectorStore] = None
_VECTOR_STORE_ERROR: Exception | None = None
_LOCAL_DOC_CACHE: List[Dict[str, str]] | None = None
_QID_ROW_PATTERN = re.compile(r"\|\s*\d+\s*\|\s*(Q\d{5})\s*\|")
_TOKEN_RE = re.compile(r"[A-Za-z0-9_/\-\.]+|[\u4e00-\u9fff]+")


def _get_store_mode() -> str:
    return os.getenv("REPORT_QA_VECTOR_STORE_MODE", "local").strip().lower()


def _get_db_config() -> tuple[str, str, str]:
    db_name = os.getenv("REPORT_QA_MILVUS_DB") or os.getenv("MILVUS_DB") or "db_crypto_report"
    user = os.getenv("REPORT_QA_MILVUS_USER") or os.getenv("MILVUS_USER") or "user_crypto_report"
    pwd = os.getenv("REPORT_QA_MILVUS_PWD") or os.getenv("MILVUS_PWD") or "xidianDBA"
    return db_name, user, pwd


def _normalize_text(value: Any) -> str:
    text = str(value or "")
    text = text.replace("<br>", "\n").replace("<br/>", "\n").replace("<br />", "\n")
    return re.sub(r"\s+", " ", text).strip()


def _build_search_text(metadata: Dict[str, Any]) -> str:
    parts = [
        _normalize_text(metadata.get("qid")),
        _normalize_text(metadata.get("qtype")),
        _normalize_text(metadata.get("title")),
        _normalize_text(metadata.get("question")),
        _normalize_text(metadata.get("options")),
        _normalize_text(metadata.get("answer")),
        _normalize_text(metadata.get("explanation")),
        _normalize_text(metadata.get("header1")),
        _normalize_text(metadata.get("header2")),
        _normalize_text(metadata.get("content")),
    ]
    return " ".join([p for p in parts if p])


def _normalize_server_uri(uri: str) -> str:
    if "://" not in uri:
        return f"http://{uri}"
    return uri


def _looks_like_db_path(value: str) -> bool:
    if "://" in value:
        return False
    path = Path(value).expanduser()
    return path.suffix == ".db" or path.exists()


def _resolve_docs_root() -> Optional[Path]:
    docs_root = _REPO_ROOT / "scripts" / "data_pipelines" / "report_qa" / "docs"
    if docs_root.exists():
        return docs_root
    return None


def _split_markdown_row(line: str) -> List[str]:
    text = line.strip()
    if not text.startswith("|"):
        return []
    if "|" not in text[1:]:
        return []
    return [cell.strip() for cell in text.strip("|").split("|")]


def _load_local_docs() -> List[Dict[str, str]]:
    global _LOCAL_DOC_CACHE
    if _LOCAL_DOC_CACHE is not None:
        return _LOCAL_DOC_CACHE

    docs_root = _resolve_docs_root()
    if docs_root is None:
        _LOCAL_DOC_CACHE = []
        return _LOCAL_DOC_CACHE

    docs: List[Dict[str, str]] = []
    for file_path in sorted(docs_root.rglob("*.md")):
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            continue
        docs.append(
            {
                "title": file_path.stem,
                "content": content,
                "source": str(file_path),
            }
        )

    _LOCAL_DOC_CACHE = docs
    return docs


def _extract_keywords(text: str) -> List[str]:
    tokens = [t.lower() for t in _TOKEN_RE.findall(text or "")]
    keywords = [t for t in tokens if len(t) >= 2]
    return keywords


def _keyword_score(query: str, text: str) -> float:
    keywords = _extract_keywords(query)
    if not keywords:
        return 0.0
    text_lower = text.lower()
    hit = sum(1 for k in keywords if k in text_lower)
    return hit / max(1, len(keywords))


def _make_snippet(content: str, keywords: List[str], limit: int = 240) -> str:
    if not content:
        return ""
    content = re.sub(r"\s+", " ", content)
    if not keywords:
        return content[:limit]
    for kw in keywords:
        idx = content.lower().find(kw.lower())
        if idx >= 0:
            start = max(0, idx - limit // 2)
            end = min(len(content), idx + limit // 2)
            return content[start:end]
    return content[:limit]


def _fallback_search_files(query: str, top_k: int) -> List[Dict[str, Any]]:
    docs = _load_local_docs()
    if not docs:
        return []

    keywords = _extract_keywords(query)
    candidates: List[Dict[str, Any]] = []
    for doc in docs:
        content = doc.get("content", "")
        score = _keyword_score(query, content)
        if score <= 0:
            continue
        snippet = _make_snippet(content, keywords)
        qid_match = _QID_ROW_PATTERN.search(snippet)
        metadata = {
            "doc_type": "fallback_file",
            "qid": qid_match.group(1) if qid_match else "",
            "qtype": "",
            "title": doc.get("title", ""),
            "question": "",
            "options": "",
            "answer": "",
            "explanation": "",
            "content": snippet,
            "source": doc.get("source", ""),
            "header1": "",
            "header2": "",
        }
        candidates.append({"metadata": metadata, "rerank_score": score})

    candidates.sort(key=lambda x: x.get("rerank_score", 0.0), reverse=True)
    return candidates[: max(1, int(top_k))]


def _lookup_question_in_files(qid: str) -> Optional[Dict[str, Any]]:
    docs_root = _resolve_docs_root()
    if docs_root is None:
        return None

    for file_path in sorted(docs_root.rglob("tableConvert.com_*.md")):
        try:
            with file_path.open("r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    if qid not in line:
                        continue
                    if not line.strip().startswith("|"):
                        continue
                    cells = _split_markdown_row(line)
                    if len(cells) < 7:
                        continue
                    row_qid = _normalize_text(cells[1]).upper()
                    if row_qid != qid:
                        continue
                    return {
                        "doc_type": "question",
                        "qid": row_qid,
                        "qtype": _normalize_text(cells[2]),
                        "question": _normalize_text(cells[3]),
                        "options": _normalize_text(cells[4]),
                        "answer": _normalize_text(cells[5]),
                        "explanation": _normalize_text("|".join(cells[6:])),
                        "title": row_qid,
                        "content": "",
                        "source": str(file_path),
                        "header1": "",
                        "header2": "",
                    }
        except Exception:
            continue
    return None


def _init_server_vector_store() -> MilvusVectorStore:
    uri = os.getenv("MILVUS_URI")
    if uri:
        uri = _normalize_server_uri(uri)
    else:
        host = os.getenv("MILVUS_HOST", "127.0.0.1")
        port = os.getenv("MILVUS_PORT", "19530")
        uri = f"http://{host}:{port}"

    db_name, user, pwd = _get_db_config()
    return MilvusVectorStore(uri=uri, db_name=db_name, user=user, pwd=pwd)


def _init_local_vector_store() -> MilvusVectorStore:
    uri = os.getenv("REPORT_QA_MILVUS_LOCAL_URI") or str(_PIPELINE_LOCAL_URI)
    path = Path(uri).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Report QA index not built: {path}")
    return MilvusVectorStore(uri=str(path), db_name="default", user="", pwd="")


def get_vector_store() -> Optional[MilvusVectorStore]:
    global _VECTOR_STORE, _VECTOR_STORE_ERROR
    if _VECTOR_STORE is not None:
        return _VECTOR_STORE
    if _VECTOR_STORE_ERROR is not None:
        return None

    try:
        mode = _get_store_mode()
        logger.info("report_qa vector store init: mode=%s", mode)
        if mode == "server":
            _VECTOR_STORE = _init_server_vector_store()
        else:
            _VECTOR_STORE = _init_local_vector_store()
        return _VECTOR_STORE
    except Exception as exc:
        _VECTOR_STORE_ERROR = exc
        logger.exception("report_qa vector store init failed: %s", exc)
        return None


def _embed_query(text: str) -> List[float]:
    try:
        return build_default_report_client_provider().build_report_embedding_model().embed_query(text)
    except Exception:
        logger.exception("report_qa embedding unavailable")
        return []


def _rerank_with_embeddings(
    query_vector: List[float], documents: List[str], top_n: int
) -> List[Dict[str, Any]]:
    embedding = build_default_report_client_provider().build_report_embedding_model()
    query_norm = math.hypot(*query_vector)
    results = []
    for index, vector in enumerate(embedding.embed_documents(documents)):
        norm = query_norm * math.hypot(*vector)
        score = sum(a * b for a, b in zip(query_vector, vector, strict=True)) / norm if norm else 0.0
        results.append({"index": index, "score": score})
    return sorted(results, key=lambda item: item["score"], reverse=True)[:top_n]


def get_question_by_id(qid: str) -> Optional[Dict[str, Any]]:
    if not qid:
        return None
    qid = qid.strip().upper()
    if not re.fullmatch(r"Q\d{5}", qid):
        return None

    vector_store = get_vector_store()
    if vector_store is None:
        return _lookup_question_in_files(qid)
    if not vector_store.collection_exists(COLLECTION_NAME):
        return _lookup_question_in_files(qid)

    rows = vector_store.query(
        col_name=COLLECTION_NAME,
        filter_expr=f"qid == '{qid}'",
        output_fields=["*"],
        limit=1,
    )
    if rows:
        return rows[0]
    return _lookup_question_in_files(qid)


def search_questions(
    query: str,
    top_k: int = 12,
    rerank_top_n: int = 6,
) -> List[Dict[str, Any]]:
    if not query or not query.strip():
        return []

    vector_store = get_vector_store()
    if vector_store is None:
        return _fallback_search_files(query, top_k)
    if not vector_store.collection_exists(COLLECTION_NAME):
        return _fallback_search_files(query, top_k)

    vector = _embed_query(query)
    if not vector:
        return _fallback_search_files(query, top_k)

    try:
        raw_results = vector_store.search(
            col_name=COLLECTION_NAME,
            vectors=[vector],
            limit=max(1, int(top_k)),
            output_fields=["*"],
        )
    except Exception:
        return _fallback_search_files(query, top_k)

    candidates: List[Dict[str, Any]] = []
    for hit_list in raw_results:
        for hit in hit_list:
            metadata = hit.metadata or {}
            text = _build_search_text(metadata)
            candidates.append(
                {
                    "id": hit.id,
                    "vector_score": hit.score,
                    "text": text,
                    "metadata": metadata,
                }
            )

    if not candidates:
        return _fallback_search_files(query, top_k)

    top_n = min(max(1, int(rerank_top_n)), len(candidates))
    use_rerank = os.getenv("REPORT_QA_USE_RERANK", "0") == "1"
    rerank_results = []

    if use_rerank:
        try:
            rerank_results = _rerank_with_embeddings(vector, [c["text"] for c in candidates], top_n)
        except Exception:
            logger.exception("report_qa reranker unavailable, fallback to vector score")

    if rerank_results:
        final_docs: List[Dict[str, Any]] = []
        seen_ids = set()
        for item in rerank_results:
            idx = item.get("index")
            if idx is None or idx < 0 or idx >= len(candidates):
                continue
            candidate = candidates[idx]
            if candidate["id"] in seen_ids:
                continue
            seen_ids.add(candidate["id"])
            candidate = dict(candidate)
            candidate["rerank_score"] = item.get("score", 0.0)
            final_docs.append(candidate)
        return final_docs

    for item in candidates:
        item["keyword_score"] = _keyword_score(query, item.get("text", ""))
    candidates.sort(
        key=lambda x: (x.get("keyword_score", 0.0), x.get("vector_score", 0.0)),
        reverse=True,
    )
    fallback_docs: List[Dict[str, Any]] = []
    for item in candidates[:top_n]:
        doc = dict(item)
        doc["rerank_score"] = doc.get("vector_score", 0.0)
        fallback_docs.append(doc)
    return fallback_docs
