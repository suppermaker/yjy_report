import json
from typing import Dict, List, Optional, Union

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from crypto_agent_core.runtime.services.chat import chat_service

# ==================== 数据模型 (OpenAI 兼容) ====================


class ChatCompletionMessage(BaseModel):
    role: str = Field(..., description="system | user | assistant | tool")
    content: Union[str, List[Dict]] #支持多模态
    name: Optional[str] = None


class ChatCompletionMetadata(BaseModel):
    chat_id: Optional[str] = None
    user_id: Optional[str] = None


class ChatCompletionRequest(BaseModel):
    model: str = Field(default="langgraph-agent", description="模型名称")
    messages: List[ChatCompletionMessage]
    stream: bool = Field(default=False, description="是否流式响应")
    temperature: float = Field(default=0.7, ge=0, le=2)
    max_tokens: int = Field(default=2000, ge=1, le=4096)
    metadata: Optional[ChatCompletionMetadata] = Field(
        default_factory=ChatCompletionMetadata
    )


# ==================== OpenAI 兼容格式化工具 ====================


def build_sse_chunk(
    run_id: str,
    content: str,
    model: str,
    *,
    role: str | None = None,
    finish_reason: str | None = None,
) -> str:
    """构建 OpenAI 兼容的 SSE 数据包。"""
    delta = {"content": content}
    if role is not None:
        delta["role"] = role
    data = {
        "id": f"chatcmpl-{run_id}",
        "object": "chat.completion.chunk",
        "created": 1677652288,
        "model": model,
        "choices": [{"index": 0, "delta": delta, "finish_reason": finish_reason}],
    }
    return f"data: {json.dumps(data, ensure_ascii=False)}\n\n"


def build_thinking_sse(run_id: str, model: str, is_start: bool) -> str:
    """构建思考标签的 SSE（可根据需要自定义格式）"""
    tag = "<thinking>\n" if is_start else "</thinking>\n"
    return build_sse_chunk(run_id, tag, model)


# ==================== 路由处理 ====================

router = APIRouter(prefix="/v1", tags=["chat"])


@router.post("/chat/completions")
async def chat_completions(request: ChatCompletionRequest):
    request.model = "密测智能体"
    """
    OpenAI 兼容的聊天补全接口
    """
    chat_id = request.metadata.chat_id if request.metadata else None
    user_id = request.metadata.user_id if request.metadata else None
    if not chat_id:
        raise HTTPException(status_code=400, detail="chat_id is required in metadata")

    # 转换消息格式
    agent_messages = chat_service.convert_messages(
        [msg.model_dump() for msg in request.messages]
    )

    if request.stream:

        async def sse_generator():
            """将业务事件流转换为 SSE 格式"""
            sent_role = False
            async for event in chat_service.stream_chat(
                messages=agent_messages, model=request.model, chat_id=chat_id, user_id=user_id
            ):
                if event.type == "done":
                    yield build_sse_chunk(event.run_id, "", request.model, finish_reason="stop")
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
                    yield build_sse_chunk(
                        event.run_id,
                        event.data,
                        request.model,
                        role="assistant" if not sent_role else None,
                    )
                    sent_role = True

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
        full_content = []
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


@router.get("/models")
async def list_models():
    """OpenAI兼容的模型列表"""
    return {
        "object": "list",
        "data": [
            {
                "id": "密测智能体",
                "object": "model",
                "created": 1677610602,
                "owned_by": "custom",
            }
        ],
    }


@router.get("/health")
async def health_check():
    return {"status": "healthy"}


