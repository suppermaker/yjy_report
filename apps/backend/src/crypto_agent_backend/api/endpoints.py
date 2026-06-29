import json
import logging
import os
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
from urllib.parse import parse_qs, urlsplit

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from crypto_agent_core.runtime.services.chat import chat_service
from crypto_agent_domain.report.tools.report_tools.writer_artifact_store_tool import default_writer_output_dir

REPORT_DOWNLOAD_ROOTS_ENV = "REPORT_DOWNLOAD_ROOTS"
REPORT_RUNTIME_ROOT_ENV = "CRYPTO_AGENT_REPORT_RUNTIME_ROOT"
DOCX_MEDIA_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
REPORT_DOWNLOAD_REDIRECT_HOSTS_ENV = "REPORT_DOWNLOAD_REDIRECT_HOSTS"
DEFAULT_REPORT_DOWNLOAD_REDIRECT_HOSTS = {"s3.cryptollm.net"}
OPENWEBUI_DEFAULT_CHAT_ID_ENV = "OPENWEBUI_DEFAULT_CHAT_ID"
OPENWEBUI_DEFAULT_USER_ID_ENV = "OPENWEBUI_DEFAULT_USER_ID"
OPENWEBUI_ALLOW_DEFAULT_IDENTITY_ENV = "OPENWEBUI_ALLOW_DEFAULT_IDENTITY"
DEFAULT_OPENWEBUI_CHAT_ID = "openwebui-local-chat"
DEFAULT_OPENWEBUI_USER_ID = "openwebui-local-user"
KG_SESSION_ID_PATTERN = re.compile(r"KG会话ID[:：]\s*([A-Za-z0-9_-]+)")
logger = logging.getLogger(__name__)

# ==================== 数据模型 (OpenAI 兼容) ====================


class ChatCompletionMessage(BaseModel):
    model_config = ConfigDict(extra="allow")

    role: str = Field(..., description="system | user | assistant | tool")
    content: Union[str, List[Dict]] #支持多模态
    name: Optional[str] = None


class ChatCompletionMetadata(BaseModel):
    model_config = ConfigDict(extra="allow")

    chat_id: Optional[str] = None
    user_id: Optional[str] = None


class ChatCompletionRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str = Field(default="sjwneo4j", description="模型名称")
    messages: List[ChatCompletionMessage]
    stream: bool = Field(default=False, description="是否流式响应")
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=2000, ge=1, le=4096)
    id: Optional[str] = None
    user: Optional[Union[str, Dict[str, Any]]] = None
    chat_id: Optional[str] = None
    thread_id: Optional[str] = None
    session_id: Optional[str] = None
    conversation_id: Optional[str] = None
    metadata: Optional[ChatCompletionMetadata] = Field(
        default_factory=ChatCompletionMetadata
    )


# ==================== OpenAI 兼容格式化工具 ====================


def build_sse_chunk(run_id: str, content: str, model: str) -> str:
    """构建 OpenAI 兼容的 SSE 数据包"""
    data = {
        "id": f"chatcmpl-{run_id}",
        "object": "chat.completion.chunk",
        "created": 1677652288,
        "model": model,
        "choices": [{"index": 0, "delta": {"content": content}, "finish_reason": None}],
    }
    return f"data: {json.dumps(data)}\n\n"


def build_thinking_sse(run_id: str, model: str, is_start: bool) -> str:
    """构建思考标签的 SSE（可根据需要自定义格式）"""
    tag = "<thinking>\n" if is_start else "</thinking>\n"
    return build_sse_chunk(run_id, tag, model)


# ==================== 路由处理 ====================

router = APIRouter(prefix="/v1", tags=["chat"])


def _download_allowed_roots() -> list[Path]:
    roots = [default_writer_output_dir().resolve()]
    runtime_root = os.environ.get(REPORT_RUNTIME_ROOT_ENV)
    if runtime_root:
        roots.append(Path(runtime_root).expanduser().resolve())
    extra_roots = os.environ.get(REPORT_DOWNLOAD_ROOTS_ENV)
    if extra_roots:
        roots.extend(Path(root).expanduser().resolve() for root in extra_roots.split(os.pathsep) if root.strip())
    return roots


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _allowed_redirect_hosts() -> set[str]:
    raw_hosts = os.environ.get(REPORT_DOWNLOAD_REDIRECT_HOSTS_ENV)
    if not raw_hosts:
        return set(DEFAULT_REPORT_DOWNLOAD_REDIRECT_HOSTS)
    return {host.strip().lower() for host in raw_hosts.split(",") if host.strip()}


def _resolve_download_redirect_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "https":
        raise HTTPException(status_code=400, detail="download redirect url must use https")
    if parsed.hostname is None or parsed.hostname.lower() not in _allowed_redirect_hosts():
        raise HTTPException(status_code=403, detail="download redirect host is not allowed")
    if not parsed.path.lower().endswith(".docx"):
        raise HTTPException(status_code=400, detail="only .docx report files can be downloaded")
    if not parsed.query:
        raise HTTPException(status_code=400, detail="download redirect url must include signed query")
    return url


def _resolve_download_file(path: str) -> Path:
    target = Path(path).expanduser().resolve()
    if target.suffix.lower() != ".docx":
        raise HTTPException(status_code=400, detail="only .docx report files can be downloaded")
    if not any(_is_relative_to(target, root) for root in _download_allowed_roots()):
        raise HTTPException(status_code=403, detail="report path is outside allowed output roots")
    if not target.is_file():
        raise HTTPException(status_code=404, detail="report file not found")
    return target


def _first_text(*values: Any) -> Optional[str]:
    for value in values:
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict):
            for key in ("id", "user_id", "userId", "chat_id", "chatId", "session_id", "conversation_id", "thread_id"):
                nested = value.get(key)
                if isinstance(nested, str) and nested.strip():
                    return nested.strip()
    return None


def _identity_from_url(value: Any, *, kind: str) -> Optional[str]:
    if not isinstance(value, str) or not value.strip():
        return None
    parsed = urlsplit(value.strip())
    query = parse_qs(parsed.query)
    query_keys = (
        ("chat_id", "chatId", "thread_id", "session_id", "conversation_id", "id")
        if kind == "chat"
        else ("user_id", "userId", "uid", "user")
    )
    for key in query_keys:
        candidate = _first_text(*(query.get(key) or []))
        if candidate:
            return candidate
    path_parts = [part for part in parsed.path.split("/") if part]
    marker_to_next = (
        {"c", "chat", "chats", "conversation", "conversations"}
        if kind == "chat"
        else {"u", "user", "users"}
    )
    for index, part in enumerate(path_parts[:-1]):
        if part in marker_to_next:
            return path_parts[index + 1]
    return None


def _message_text(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            if isinstance(item, dict):
                item_type = item.get("type")
                if item_type in {"text", "input_text"} and item.get("text") is not None:
                    parts.append(str(item.get("text")))
                elif item.get("content") is not None:
                    parts.append(str(item.get("content")))
        return "\n".join(parts)
    return str(value or "")


def _kg_session_id_from_messages(messages: list[ChatCompletionMessage]) -> Optional[str]:
    for message in reversed(messages):
        text = _message_text(message.content)
        match = KG_SESSION_ID_PATTERN.search(text)
        if match:
            return match.group(1).strip()
    return None


def _new_kg_session_id() -> str:
    return f"kg-{uuid.uuid4()}"


def _metadata_value(metadata: Optional[ChatCompletionMetadata], *keys: str) -> Optional[str]:
    if metadata is None:
        return None
    data = metadata.model_dump()
    extra = getattr(metadata, "__pydantic_extra__", None)
    if extra:
        data.update(extra)
    return _first_text(*(data.get(key) for key in keys))


def _request_extra_value(request: ChatCompletionRequest, *keys: str) -> Optional[str]:
    extra = getattr(request, "__pydantic_extra__", None) or {}
    return _first_text(*(extra.get(key) for key in keys))


def _header_value(raw_request: Request, *keys: str) -> Optional[str]:
    return _first_text(*(raw_request.headers.get(key) for key in keys))


def _header_url_identity(raw_request: Request, *, kind: str) -> Optional[str]:
    return _first_text(
        *(
            _identity_from_url(raw_request.headers.get(key), kind=kind)
            for key in (
                "referer",
                "referrer",
                "x-current-url",
                "x-openwebui-url",
                "x-openwebui-chat-url",
            )
        )
    )


def _configured_openwebui_identity() -> tuple[str, str]:
    chat_id = os.getenv(OPENWEBUI_DEFAULT_CHAT_ID_ENV, DEFAULT_OPENWEBUI_CHAT_ID)
    user_id = os.getenv(OPENWEBUI_DEFAULT_USER_ID_ENV, DEFAULT_OPENWEBUI_USER_ID)
    return chat_id, user_id


def _allow_default_openwebui_identity() -> bool:
    return os.getenv(OPENWEBUI_ALLOW_DEFAULT_IDENTITY_ENV, "false").strip().lower() in {"1", "true", "yes", "on"}


def _resolve_request_identity(request: ChatCompletionRequest, raw_request: Request) -> tuple[str, str]:
    chat_id = _first_text(
        _metadata_value(
            request.metadata,
            "chat_id",
            "id",
            "session_id",
            "conversation_id",
            "thread_id",
        ),
        _request_extra_value(request, "chat_id", "id", "session_id", "conversation_id", "thread_id"),
        request.chat_id,
        request.id,
        request.thread_id,
        request.session_id,
        request.conversation_id,
        _header_value(
            raw_request,
            "x-openwebui-chat-id",
            "x-openwebui-session-id",
            "x-chat-id",
            "x-session-id",
            "x-conversation-id",
        ),
        _header_url_identity(raw_request, kind="chat"),
    )
    user_id = _first_text(
        _metadata_value(request.metadata, "user_id", "user", "uid", "userId"),
        _request_extra_value(request, "user_id", "user", "uid", "userId"),
        request.user,
        _header_value(
            raw_request,
            "x-openwebui-user-id",
            "x-openwebui-user-name",
            "x-user-id",
            "x-user",
        ),
        _header_url_identity(raw_request, kind="user"),
    )
    if not chat_id or not user_id:
        extra = getattr(request, "__pydantic_extra__", None) or {}
        missing = [
            field_name
            for field_name, value in (("chat_id", chat_id), ("user_id", user_id))
            if not value
        ]
        logger.warning(
            "OpenWebUI chat request did not include required identity fields. "
            "missing=%s body_keys=%s metadata_extra_keys=%s header_keys=%s",
            missing,
            sorted(
                {
                    "model",
                    "messages",
                    "stream",
                    "temperature",
                    "max_tokens",
                    "metadata",
                    *extra.keys(),
                }
            ),
            sorted((getattr(request.metadata, "__pydantic_extra__", None) or {}).keys())
            if request.metadata
            else [],
            sorted(raw_request.headers.keys()),
        )
        if not chat_id:
            chat_id = _kg_session_id_from_messages(request.messages) or _new_kg_session_id()
            logger.info("Issued server-side KG session id for OpenWebUI request: %s", chat_id)
        if not user_id:
            if not _allow_default_openwebui_identity():
                user_id = f"kg-user-{chat_id}"
            else:
                _, configured_user_id = _configured_openwebui_identity()
                user_id = configured_user_id
    return chat_id, user_id


@router.post("/chat/completions")
async def chat_completions(request: ChatCompletionRequest, raw_request: Request):
    request.model = "密测智能体"
    """
    OpenAI 兼容的聊天补全接口
    """
    chat_id, user_id = _resolve_request_identity(request, raw_request)

    # 转换消息格式
    agent_messages = chat_service.convert_messages(
        [msg.model_dump() for msg in request.messages]
    )

    if request.stream:

        async def sse_generator():
            """将业务事件流转换为 SSE 格式"""
            if str(chat_id).startswith("kg-"):
                yield build_sse_chunk(
                    chat_id,
                    f"KG会话ID：{chat_id}\n",
                    request.model,
                )
            async for event in chat_service.stream_chat(
                messages=agent_messages, model=request.model, chat_id=chat_id, user_id=user_id
            ):
                if event.type == "done":
                    yield "data: [DONE]\n\n"
                    return

                elif event.type == "thinking_start":
                    yield build_thinking_sse(event.run_id, request.model, is_start=True)

                elif event.type == "thinking_end":
                    yield build_thinking_sse(
                        event.run_id, request.model, is_start=False
                    )

                elif event.type == "error":
                    yield build_sse_chunk(event.run_id, event.data, request.model)

                elif event.type == "content" and event.data:
                    yield build_sse_chunk(event.run_id, event.data, request.model)

        return StreamingResponse(
            sse_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲
            },
        )

    else:
        # 非流式响应（需要聚合内容）
        full_content = [f"KG会话ID：{chat_id}\n"] if str(chat_id).startswith("kg-") else []
        async for event in chat_service.stream_chat(
            messages=agent_messages, model=request.model, chat_id=chat_id, user_id = user_id
        ):
            if event.type == "content":
                full_content.append(event.data)
            elif event.type == "error":
                raise HTTPException(status_code=500, detail=event.data)

        return {
            "id": f"chatcmpl-{chat_id}",
            "object": "chat.completion",
            "created": 1677652288,
            "model": request.model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": "".join(full_content)},
                    "finish_reason": "stop",
                }
            ],
        }


@router.get("/report/download")
async def download_report(path: str = Query(..., description="Absolute report .docx path under report output root")):
    target = _resolve_download_file(path)
    return FileResponse(
        path=target,
        filename=target.name,
        media_type=DOCX_MEDIA_TYPE,
    )


@router.get("/report/download-url")
async def download_report_url(url: str = Query(..., description="Signed https report download URL")):
    return RedirectResponse(_resolve_download_redirect_url(url), status_code=307)


@router.get("/models")
async def list_models():
    """OpenAI兼容的模型列表"""
    return {
        "object": "list",
        "data": [
            {
                "id": "sjwneo4j",
                "object": "model",
                "created": 1677610602,
                "owned_by": "custom",
            }
        ],
    }


@router.get("/health")
async def health_check():
    return {"status": "healthy"}
