from types import SimpleNamespace

from crypto_agent_backend.api.endpoints import ChatCompletionRequest, _resolve_request_identity


def _request(headers: dict[str, str]):
    return SimpleNamespace(headers=headers)


def test_resolve_request_identity_reads_openwebui_referer_chat_id() -> None:
    request = ChatCompletionRequest(
        messages=[{"role": "user", "content": "hello"}],
        metadata={},
    )

    chat_id, user_id = _resolve_request_identity(
        request,
        _request(
            {
                "referer": "http://172.18.12.6:3081/api/v1/chats/15f1c86d-d008-4773-b2f1-b6991881892c",
                "x-openwebui-user-id": "a979bbed-b2df-40cf-a5f8-cb0b8e541abe",
            }
        ),
    )

    assert chat_id == "15f1c86d-d008-4773-b2f1-b6991881892c"
    assert user_id == "a979bbed-b2df-40cf-a5f8-cb0b8e541abe"


def test_resolve_request_identity_keeps_explicit_metadata_priority() -> None:
    request = ChatCompletionRequest(
        messages=[{"role": "user", "content": "hello"}],
        metadata={"chat_id": "explicit-chat", "user_id": "explicit-user"},
    )

    chat_id, user_id = _resolve_request_identity(
        request,
        _request(
            {
                "referer": "http://localhost:3081/api/v1/chats/url-chat",
                "x-openwebui-user-id": "url-user",
            }
        ),
    )

    assert chat_id == "explicit-chat"
    assert user_id == "explicit-user"


def test_resolve_request_identity_issues_server_kg_session_id(monkeypatch) -> None:
    monkeypatch.delenv("OPENWEBUI_ALLOW_DEFAULT_IDENTITY", raising=False)
    monkeypatch.setattr("crypto_agent_backend.api.endpoints._new_kg_session_id", lambda: "kg-test-session")
    request = ChatCompletionRequest(
        messages=[{"role": "user", "content": "hello"}],
        metadata={},
    )

    chat_id, user_id = _resolve_request_identity(request, _request({}))

    assert chat_id == "kg-test-session"
    assert user_id == "kg-user-kg-test-session"


def test_resolve_request_identity_reuses_kg_session_id_from_history() -> None:
    request = ChatCompletionRequest(
        messages=[
            {"role": "assistant", "content": "KG会话ID：kg-existing-session\n已完成处理。"},
            {"role": "user", "content": "继续生成报告"},
        ],
        metadata={},
    )

    chat_id, user_id = _resolve_request_identity(request, _request({}))

    assert chat_id == "kg-existing-session"
    assert user_id == "kg-user-kg-existing-session"
