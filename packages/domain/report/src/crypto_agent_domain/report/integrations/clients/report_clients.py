from __future__ import annotations

import asyncio
import os
from dataclasses import dataclass
from typing import Any, Callable

import requests


DEFAULT_REPORT_CHAT_MODEL = "Qwen3.8-27B-Uncensored-FP8"
DEFAULT_REPORT_CHAT_BASE_URL = "http://127.0.0.1:8000/v1"
DEFAULT_REPORT_EMBEDDING_MODEL = "Qwen3-Embedding-0.6B"
DEFAULT_REPORT_EMBEDDING_BASE_URL = "http://127.0.0.1:8001/v1"
_LOCAL_API_KEY = "EMPTY"


@dataclass(frozen=True)
class ChatModelSpec:
    """Report workflow chat model wiring sourced from environment variables."""

    model: str
    temperature: float
    api_key_env: str = "REPORT_LLM_API_KEY"
    base_url_env: str = "REPORT_LLM_BASE_URL"
    model_env: str | None = None
    timeout_seconds: float = 120.0
    max_retries: int = 1
    max_tokens: int | None = None
    timeout_env: str | None = None
    max_retries_env: str | None = None
    max_tokens_env: str | None = None


@dataclass(frozen=True)
class OpenAICompatibleSpec:
    """OpenAI-compatible client wiring sourced from environment variables."""

    api_key_env: str
    base_url: str
    base_url_env: str | None = None


@dataclass(frozen=True)
class EmbeddingModelSpec:
    """Embedding model wiring sourced from environment variables."""

    model: str
    api_key_env: str = "REPORT_EMBEDDING_API_KEY"
    base_url: str = DEFAULT_REPORT_EMBEDDING_BASE_URL
    base_url_env: str = "REPORT_EMBEDDING_BASE_URL"
    model_env: str = "REPORT_EMBEDDING_MODEL"


@dataclass(frozen=True)
class MilvusVectorStoreSpec:
    """Local Milvus vector store settings for report document embedding."""

    collection_name: str = "security_knowledge"
    chunk_size: int = 100
    chunk_overlap: int = 30
    separators: tuple[str, ...] = ("\n\n", "\n", "。", "！", "，", "")


PREPROCESSOR_CHAT_MODEL = ChatModelSpec(
    model=DEFAULT_REPORT_CHAT_MODEL,
    temperature=0,
    model_env="REPORT_PREPROCESSOR_LLM_MODEL",
    timeout_seconds=300.0,
    max_retries=1,
    max_tokens=4096,
    timeout_env="REPORT_PREPROCESSOR_LLM_TIMEOUT_SECONDS",
    max_retries_env="REPORT_PREPROCESSOR_LLM_MAX_RETRIES",
    max_tokens_env="REPORT_PREPROCESSOR_LLM_MAX_TOKENS",
)
WRITER_CHAT_MODEL = ChatModelSpec(
    model=DEFAULT_REPORT_CHAT_MODEL,
    temperature=0.1,
    model_env="REPORT_WRITER_LLM_MODEL",
    timeout_seconds=300.0,
    max_retries=1,
    max_tokens=12000,
    timeout_env="REPORT_WRITER_LLM_TIMEOUT_SECONDS",
    max_retries_env="REPORT_WRITER_LLM_MAX_RETRIES",
    max_tokens_env="REPORT_WRITER_LLM_MAX_TOKENS",
)
ROUTER_CHAT_MODEL = ChatModelSpec(
    model=DEFAULT_REPORT_CHAT_MODEL,
    temperature=0,
    model_env="REPORT_ROUTER_LLM_MODEL",
    timeout_seconds=120.0,
    max_retries=1,
    max_tokens=512,
    timeout_env="REPORT_ROUTER_LLM_TIMEOUT_SECONDS",
    max_retries_env="REPORT_ROUTER_LLM_MAX_RETRIES",
    max_tokens_env="REPORT_ROUTER_LLM_MAX_TOKENS",
)
ORCHESTRATOR_CHAT_MODEL = ChatModelSpec(
    model=DEFAULT_REPORT_CHAT_MODEL,
    temperature=0,
    model_env="REPORT_ORCHESTRATOR_LLM_MODEL",
    timeout_seconds=120.0,
    max_retries=1,
    timeout_env="REPORT_ORCHESTRATOR_LLM_TIMEOUT_SECONDS",
    max_retries_env="REPORT_ORCHESTRATOR_LLM_MAX_RETRIES",
    max_tokens_env="REPORT_ORCHESTRATOR_LLM_MAX_TOKENS",
)
QA_CHAT_MODEL = ChatModelSpec(
    model=DEFAULT_REPORT_CHAT_MODEL,
    temperature=0,
    model_env="REPORT_QA_LLM_MODEL",
    timeout_seconds=120.0,
    max_retries=1,
    timeout_env="REPORT_QA_LLM_TIMEOUT_SECONDS",
    max_retries_env="REPORT_QA_LLM_MAX_RETRIES",
    max_tokens_env="REPORT_QA_LLM_MAX_TOKENS",
)
REPORT_OPENAI_CLIENT = OpenAICompatibleSpec(
    api_key_env="REPORT_LLM_API_KEY",
    base_url=DEFAULT_REPORT_CHAT_BASE_URL,
    base_url_env="REPORT_LLM_BASE_URL",
)
REPORT_EMBEDDING_MODEL = EmbeddingModelSpec(model=DEFAULT_REPORT_EMBEDDING_MODEL)
REPORT_MILVUS_VECTOR_STORE = MilvusVectorStoreSpec()

ChatModelFactory = Callable[[ChatModelSpec], Any]
OpenAICompatibleClientFactory = Callable[[OpenAICompatibleSpec], Any]
EmbeddingModelFactory = Callable[[EmbeddingModelSpec], Any]
VectorStoreRuntimeFactory = Callable[[MilvusVectorStoreSpec, Any], "ReportVectorStoreRuntime"]
HttpRequestFunc = Callable[..., Any]


class ReportHttpClient:
    """Async boundary for report workflow HTTP calls.

    The implementation intentionally preserves the existing synchronous
    requests client semantics and moves thread offloading into one reusable
    runtime component.
    """

    def __init__(self, request_func: HttpRequestFunc | None = None) -> None:
        self._request_func = request_func or requests.request

    def request_sync(self, method: str, url: str, **kwargs: Any) -> Any:
        return self._request_func(method, url, **kwargs)

    async def request(self, method: str, url: str, **kwargs: Any) -> Any:
        return await asyncio.to_thread(self.request_sync, method, url, **kwargs)

    async def get(self, url: str, **kwargs: Any) -> Any:
        return await self.request("GET", url, **kwargs)

    async def post(self, url: str, **kwargs: Any) -> Any:
        return await self.request("POST", url, **kwargs)


class ReportVectorStoreRuntime:
    """Runtime wrapper for document embedding and local Milvus query."""

    def __init__(
        self,
        *,
        spec: MilvusVectorStoreSpec,
        embedding_model: Any,
        milvus_cls: Any,
        text_splitter_factory: Callable[..., Any],
    ) -> None:
        self.spec = spec
        self.embedding_model = embedding_model
        self._milvus_cls = milvus_cls
        self._text_splitter_factory = text_splitter_factory

    def embed(self, uri: str, content: str) -> str:
        splitter = self._text_splitter_factory(
            chunk_size=self.spec.chunk_size,
            chunk_overlap=self.spec.chunk_overlap,
            separators=list(self.spec.separators),
        )
        chunks = splitter.split_text(content)
        self._milvus_cls.from_texts(
            texts=chunks,
            embedding=self.embedding_model,
            connection_args={"uri": f"{uri}.db"},
            collection_name=self.spec.collection_name,
            drop_old=True,
        )
        return f"{uri}.db"

    def query(self, uri: str, query: str, k: int = 3) -> Any:
        vector_db = self._milvus_cls(
            embedding_function=self.embedding_model,
            connection_args={"uri": uri},
            collection_name=self.spec.collection_name,
        )
        return vector_db.similarity_search_with_score(query, k)


class ReportClientProvider:
    """Factory and holder for external clients used by report workflows."""

    def __init__(
        self,
        *,
        chat_model_factory: ChatModelFactory | None = None,
        openai_client_factory: OpenAICompatibleClientFactory | None = None,
        embedding_model_factory: EmbeddingModelFactory | None = None,
        vector_store_runtime_factory: VectorStoreRuntimeFactory | None = None,
        http_client: ReportHttpClient | None = None,
    ) -> None:
        self._chat_model_factory = chat_model_factory or _build_chat_model
        self._openai_client_factory = openai_client_factory or _build_openai_compatible_client
        self._embedding_model_factory = embedding_model_factory or _build_embedding_model
        self._vector_store_runtime_factory = vector_store_runtime_factory or _build_vector_store_runtime
        self.http = http_client or ReportHttpClient()

    def build_chat_model(self, spec: ChatModelSpec) -> Any:
        return self._chat_model_factory(spec)

    def build_preprocessor_llm(self) -> Any:
        return self.build_chat_model(PREPROCESSOR_CHAT_MODEL)

    def build_writer_llm(self) -> Any:
        return self.build_chat_model(WRITER_CHAT_MODEL)

    def build_router_llm(self) -> Any:
        return self.build_chat_model(ROUTER_CHAT_MODEL)

    def build_orchestrator_llm(self) -> Any:
        return self.build_chat_model(ORCHESTRATOR_CHAT_MODEL)

    def build_qa_llm(self) -> Any:
        return self.build_chat_model(QA_CHAT_MODEL)

    def build_openai_compatible_client(self, spec: OpenAICompatibleSpec) -> Any:
        return self._openai_client_factory(spec)

    def build_report_openai_client(self) -> Any:
        return self.build_openai_compatible_client(REPORT_OPENAI_CLIENT)

    def build_embedding_model(self, spec: EmbeddingModelSpec) -> Any:
        return self._embedding_model_factory(spec)

    def build_report_embedding_model(self) -> Any:
        return self.build_embedding_model(REPORT_EMBEDDING_MODEL)

    def build_vector_store_runtime(
        self,
        spec: MilvusVectorStoreSpec,
        embedding_model: Any | None = None,
    ) -> ReportVectorStoreRuntime:
        model = embedding_model if embedding_model is not None else self.build_report_embedding_model()
        return self._vector_store_runtime_factory(spec, model)

    def build_document_vector_store_runtime(self) -> ReportVectorStoreRuntime:
        return self.build_vector_store_runtime(REPORT_MILVUS_VECTOR_STORE)


def build_default_report_client_provider() -> ReportClientProvider:
    return ReportClientProvider()


def _build_chat_model(spec: ChatModelSpec) -> Any:
    from langchain_openai import ChatOpenAI

    model = _env_str(spec.model_env, spec.model)
    api_key = _env_value(spec.api_key_env, _LOCAL_API_KEY)
    base_url = _env_value(spec.base_url_env, DEFAULT_REPORT_CHAT_BASE_URL)
    return ChatOpenAI(
        model=model,
        temperature=spec.temperature,
        api_key=api_key,
        base_url=base_url,
        timeout=_env_float(spec.timeout_env, spec.timeout_seconds),
        max_retries=_env_int(spec.max_retries_env, spec.max_retries),
        max_tokens=_env_optional_int(spec.max_tokens_env, spec.max_tokens),
        extra_body=report_llm_extra_body(),
        disable_streaming="tool_calling",
    )


def _env_value(name: str | None, default: str) -> str:
    value = os.getenv(name, "").strip() if name else ""
    return value or default


def _env_str(env_name: str | None, default: str) -> str:
    return _env_value(env_name, _env_value("REPORT_LLM_MODEL", default))


def get_report_vision_model_name() -> str:
    return _env_str("REPORT_VISION_LLM_MODEL", DEFAULT_REPORT_CHAT_MODEL)


def report_llm_extra_body() -> dict[str, Any]:
    return {"enable_thinking": False, "chat_template_kwargs": {"enable_thinking": False}}


def _env_float(env_name: str | None, default: float) -> float:
    if not env_name:
        return default
    raw_value = os.getenv(env_name)
    if raw_value is None or not raw_value.strip():
        return default
    try:
        value = float(raw_value)
    except ValueError as exc:
        raise ValueError(f"{env_name} must be a float.") from exc
    if value <= 0:
        raise ValueError(f"{env_name} must be greater than 0.")
    return value


def _env_int(env_name: str | None, default: int) -> int:
    if not env_name:
        return default
    raw_value = os.getenv(env_name)
    if raw_value is None or not raw_value.strip():
        return default
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{env_name} must be an integer.") from exc
    if value < 0:
        raise ValueError(f"{env_name} must be greater than or equal to 0.")
    return value


def _env_optional_int(env_name: str | None, default: int | None) -> int | None:
    if not env_name:
        return default
    raw_value = os.getenv(env_name)
    if raw_value is None or not raw_value.strip():
        return default
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{env_name} must be an integer.") from exc
    if value <= 0:
        raise ValueError(f"{env_name} must be greater than 0.")
    return value


def _build_openai_compatible_client(spec: OpenAICompatibleSpec) -> Any:
    from openai import OpenAI

    return OpenAI(
        api_key=_env_value(spec.api_key_env, _LOCAL_API_KEY),
        base_url=_env_value(spec.base_url_env, spec.base_url),
    )


def _build_embedding_model(spec: EmbeddingModelSpec) -> Any:
    from langchain_openai import OpenAIEmbeddings

    return OpenAIEmbeddings(
        model=_env_value(spec.model_env, spec.model),
        api_key=_env_value(spec.api_key_env, _LOCAL_API_KEY),
        base_url=_env_value(spec.base_url_env, spec.base_url),
        # Send text, not OpenAI-tokenizer IDs, to the Qwen tokenizer on vLLM.
        check_embedding_ctx_length=False,
        chunk_size=32,
        request_timeout=120,
    )


def _build_vector_store_runtime(spec: MilvusVectorStoreSpec, embedding_model: Any) -> ReportVectorStoreRuntime:
    from langchain_milvus import Milvus
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    return ReportVectorStoreRuntime(
        spec=spec,
        embedding_model=embedding_model,
        milvus_cls=Milvus,
        text_splitter_factory=RecursiveCharacterTextSplitter,
    )
