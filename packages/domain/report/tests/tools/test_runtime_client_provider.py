from __future__ import annotations

import asyncio

from crypto_agent_domain.report.tools import (
    ChatModelSpec,
    REPORT_OPENAI_CLIENT,
    REPORT_EMBEDDING_MODEL,
    EmbeddingModelSpec,
    OpenAICompatibleSpec,
    PREPROCESSOR_CHAT_MODEL,
    REPORT_MILVUS_VECTOR_STORE,
    WRITER_CHAT_MODEL,
    ReportClientProvider,
    ReportHttpClient,
    ReportVectorStoreRuntime,
)


def test_report_client_provider_uses_named_chat_specs() -> None:
    captured: list[ChatModelSpec] = []

    def fake_chat_factory(spec: ChatModelSpec) -> dict[str, object]:
        captured.append(spec)
        return {"model": spec.model, "temperature": spec.temperature}

    provider = ReportClientProvider(chat_model_factory=fake_chat_factory)

    assert provider.build_preprocessor_llm() == {"model": "Qwen3.8-27B-FP8", "temperature": 0}
    assert provider.build_writer_llm() == {"model": "Qwen3.8-27B-FP8", "temperature": 0.1}
    assert captured == [PREPROCESSOR_CHAT_MODEL, WRITER_CHAT_MODEL]


def test_report_client_provider_uses_named_openai_compatible_specs() -> None:
    captured: list[OpenAICompatibleSpec] = []

    def fake_openai_factory(spec: OpenAICompatibleSpec) -> dict[str, object]:
        captured.append(spec)
        return {"base_url": spec.base_url, "api_key_env": spec.api_key_env}

    provider = ReportClientProvider(openai_client_factory=fake_openai_factory)

    assert provider.build_report_openai_client() == {
        "base_url": "http://127.0.0.1:8000/v1",
        "api_key_env": "REPORT_LLM_API_KEY",
    }
    assert captured == [REPORT_OPENAI_CLIENT]


def test_default_openai_compatible_client_allows_base_url_env_override(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakeOpenAI:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setenv("REPORT_LLM_API_KEY", "test-key")
    monkeypatch.setenv("REPORT_LLM_BASE_URL", "https://dashscope-proxy.example/v1")
    monkeypatch.setattr("openai.OpenAI", FakeOpenAI)

    provider = ReportClientProvider()
    provider.build_report_openai_client()

    assert captured == {
        "api_key": "test-key",
        "base_url": "https://dashscope-proxy.example/v1",
    }


def test_default_chat_model_uses_bounded_timeout_and_retries(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakeChatOpenAI:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setenv("REPORT_LLM_API_KEY", "test-key")
    monkeypatch.setenv("REPORT_LLM_BASE_URL", "https://qwen-proxy.example/v1")
    monkeypatch.setenv("REPORT_WRITER_LLM_TIMEOUT_SECONDS", "15.5")
    monkeypatch.setenv("REPORT_WRITER_LLM_MAX_RETRIES", "0")
    monkeypatch.setenv("REPORT_WRITER_LLM_MAX_TOKENS", "1234")
    monkeypatch.setattr("langchain_openai.ChatOpenAI", FakeChatOpenAI)

    provider = ReportClientProvider()
    provider.build_writer_llm()

    assert captured == {
        "model": "Qwen3.8-27B-FP8",
        "temperature": 0.1,
        "api_key": "test-key",
        "base_url": "https://qwen-proxy.example/v1",
        "timeout": 15.5,
        "max_retries": 0,
        "max_tokens": 1234,
        "extra_body": {"chat_template_kwargs": {"enable_thinking": False}},
        "disable_streaming": "tool_calling",
    }


def test_report_client_provider_uses_named_embedding_specs() -> None:
    captured: list[EmbeddingModelSpec] = []

    def fake_embedding_factory(spec: EmbeddingModelSpec) -> dict[str, object]:
        captured.append(spec)
        return {"model": spec.model, "api_key_env": spec.api_key_env}

    provider = ReportClientProvider(embedding_model_factory=fake_embedding_factory)

    assert provider.build_report_embedding_model() == {
        "model": "Qwen3-Embedding-0.6B",
        "api_key_env": "REPORT_EMBEDDING_API_KEY",
    }
    assert captured == [REPORT_EMBEDDING_MODEL]


def test_report_vector_store_runtime_embeds_and_queries_with_configured_clients() -> None:
    calls: list[tuple[str, dict[str, object]]] = []

    class FakeSplitter:
        def __init__(self, **kwargs: object) -> None:
            calls.append(("splitter", kwargs))

        def split_text(self, content: str) -> list[str]:
            assert content == "甲。乙"
            return ["甲", "乙"]

    class FakeMilvus:
        def __init__(self, **kwargs: object) -> None:
            calls.append(("milvus_init", kwargs))

        @classmethod
        def from_texts(cls, **kwargs: object) -> object:
            calls.append(("from_texts", kwargs))
            return cls()

        def similarity_search_with_score(self, query: str, k: int) -> list[tuple[str, float]]:
            calls.append(("query", {"query": query, "k": k}))
            return [("doc", 0.1)]

    runtime = ReportVectorStoreRuntime(
        spec=REPORT_MILVUS_VECTOR_STORE,
        embedding_model={"embedding": True},
        milvus_cls=FakeMilvus,
        text_splitter_factory=FakeSplitter,
    )

    assert runtime.embed("/tmp/vector-a", "甲。乙") == "/tmp/vector-a.db"
    assert runtime.query("/tmp/vector-a.db", "甲", 1) == [("doc", 0.1)]
    assert calls[0][0] == "splitter"
    assert calls[1] == (
        "from_texts",
        {
            "texts": ["甲", "乙"],
            "embedding": {"embedding": True},
            "connection_args": {"uri": "/tmp/vector-a.db"},
            "collection_name": "security_knowledge",
            "drop_old": True,
        },
    )


def test_report_client_provider_builds_vector_store_runtime_from_factories() -> None:
    captured: list[object] = []

    def fake_embedding_factory(spec: EmbeddingModelSpec) -> dict[str, str]:
        captured.append(spec)
        return {"embedding": spec.model}

    def fake_runtime_factory(spec: object, embedding_model: object) -> dict[str, object]:
        captured.extend([spec, embedding_model])
        return {"spec": spec, "embedding_model": embedding_model}

    provider = ReportClientProvider(
        embedding_model_factory=fake_embedding_factory,
        vector_store_runtime_factory=fake_runtime_factory,
    )

    runtime = provider.build_document_vector_store_runtime()

    assert runtime == {
        "spec": REPORT_MILVUS_VECTOR_STORE,
        "embedding_model": {"embedding": "Qwen3-Embedding-0.6B"},
    }
    assert captured == [REPORT_EMBEDDING_MODEL, REPORT_MILVUS_VECTOR_STORE, {"embedding": "Qwen3-Embedding-0.6B"}]


def test_default_embedding_model_uses_local_vllm_and_sends_text(monkeypatch) -> None:
    captured = {}
    for key in ("REPORT_EMBEDDING_API_KEY", "REPORT_EMBEDDING_BASE_URL", "REPORT_EMBEDDING_MODEL"):
        monkeypatch.delenv(key, raising=False)

    def capture(**kwargs):
        captured.update(kwargs)

    monkeypatch.setattr("langchain_openai.OpenAIEmbeddings", capture)
    ReportClientProvider().build_report_embedding_model()
    assert captured["model"] == "Qwen3-Embedding-0.6B"
    assert captured["base_url"] == "http://127.0.0.1:8001/v1"
    assert captured["api_key"] == "EMPTY"
    assert captured["check_embedding_ctx_length"] is False


def test_report_http_client_runs_requests_through_single_async_boundary() -> None:
    calls: list[tuple[str, str, dict[str, object]]] = []

    def fake_request(method: str, url: str, **kwargs: object) -> dict[str, object]:
        calls.append((method, url, kwargs))
        return {"ok": True, "method": method, "url": url}

    async def run() -> None:
        client = ReportHttpClient(request_func=fake_request)
        response = await client.post("https://example.test/api", json={"a": 1})

        assert response == {"ok": True, "method": "POST", "url": "https://example.test/api"}
        assert calls == [("POST", "https://example.test/api", {"json": {"a": 1}})]

    asyncio.run(run())
