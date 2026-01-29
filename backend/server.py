import json
from typing import TypedDict, Annotated

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.responses import StreamingResponse
from langchain_core.messages import (
    convert_to_openai_messages,
    message_chunk_to_message, ToolMessage
)
from langgraph.graph import add_messages
from typing import List, Optional, Any

load_dotenv()

from crypto_agent.graph import graph  # noqa: E402

app = FastAPI(
    title="API for openwebui-pipelines",
    description="API for openwebui-pipelines",
)

class State(TypedDict):
    messages: Annotated[list, add_messages]
    chat_id: Optional[str] = None


@app.post("/openwebui-pipelines/api/stream")
async def stream(inputs: dict):  # 建议直接用 dict 接收，兼容性最好

    print("\n========== 收到 Pipeline 请求 ==========")

    metadata = inputs.get("metadata", {})
    body = inputs.get("original_body", {})

    print(f"📋 Metadata 内容:\n{json.dumps(metadata, ensure_ascii=False, indent=2)}")
    print(f"📦 Body 内容:\n{json.dumps(body, ensure_ascii=False, indent=2)}")

    # 2. 获取 chat_id
    chat_id = inputs.get("chat_id")
    # 如果 metadata 里有，优先用 metadata 的
    if not chat_id and metadata:
        chat_id = metadata.get("chat_id")
    user = body.get("user") or inputs.get("user") or metadata.get("user") or {}
    user_id = user.get("id")
    print(f"🆔 最终使用的会话ID: {chat_id}")
    print("========================================\n")


    graph_inputs = {"messages": inputs.get("messages", [])}

    config = {
        "configurable": {
            "thread_id": chat_id or "default_thread",
            "user_id": user_id,
        },
        "recursion_limit": 100
    }

    async def event_stream():

        async for event in graph.astream(input=graph_inputs, stream_mode="messages", subgraphs=True, config=config):
            message = message_chunk_to_message(event[1][0])
            if isinstance(message, ToolMessage):
                if convert_to_openai_messages(message)['content'] == 'Task completed. No further action required.':
                    yield '</thinking>'
                else:
                    yield "\n> - `🛠️` 工具调用成功\n"
                continue

            yield convert_to_openai_messages(message)['content']

    return StreamingResponse(event_stream(), media_type="application/json")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
