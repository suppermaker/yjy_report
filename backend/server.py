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
async def stream(inputs:State):
    thread_id = inputs.get("chat_id") or "default_thread"
    config = {
        "configurable": {
            "thread_id": thread_id
        },
        "recursion_limit": 60
    }
    print("thread_id:  " + thread_id)
    graph_input = {"messages": inputs.get("messages")}
    async def event_stream():
        # try:
        print(f"\nReceived inputs: {graph_input}\n")
        async for event in graph.astream(input=graph_input, stream_mode="messages", subgraphs=True, config=config):
            # print(f"\nReceived event: {event}\n")
            # get first element of tuple
            message = message_chunk_to_message(event[1][0])
            if isinstance(message, ToolMessage):
                if convert_to_openai_messages(message)['content']=='Task completed. No further action required.':
                    yield '</thinking>'
                else:
                    yield "\n> - `🛠️` 工具调用成功\n"
                continue
            # print(f"\nConverted event: {message}\n")

            yield convert_to_openai_messages(message)['content']
        # except Exception as e:
        #     print(f"An error occurred: {e}")

    return StreamingResponse(event_stream(), media_type="application/json")

if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8006)
