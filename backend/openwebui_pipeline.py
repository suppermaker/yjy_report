from typing import List, Union, Generator, Iterator
import requests
from pydantic import BaseModel, Field
import json

from typing import List, Union, Generator, Iterator
import requests
from pydantic import BaseModel, Field


class Pipeline:
    class Valves(BaseModel):
        # 你的 Server 地址
        BACKEND_URL: str = Field(default="http://172.18.12.6:8000")

    def __init__(self):
        self.valves = self.Valves()
        self.id = "LangGraph Agent (Stream)"
        self.name = "LangGraph Agent (Stream)"

    async def on_startup(self):
        print(f"on_startup: {__name__}")

    async def on_shutdown(self):
        print(f"on_shutdown: {__name__}")

    def pipe(
            self,
            user_message: str,
            model_id: str,
            messages: List[dict],
            body: dict,
            metadata: dict = {},
            chat_id: str = None
    ) -> Union[str, Generator, Iterator]:

        # 如果消息里包含 OpenWebUI 的标准生成标题提示词，直接拦截，不发给 Server
        if messages and messages[-1]['role'] == 'user':
            last_content = messages[-1]['content']
            if "Generate a concise" in last_content and "summarizing the chat history" in last_content:
                print("🚫 检测到 OpenWebUI 正在请求生成标题，跳过 Agent 处理...")
                return '{ "title": "New Chat" }'


        url = f'{self.valves.BACKEND_URL}/openwebui-pipelines/api/stream'
        headers = {
            'accept': 'application/json',
            'Content-Type': 'application/json'
        }

        final_chat_id = chat_id

        if not final_chat_id:
            final_chat_id = metadata.get('chat_id')

        if not final_chat_id:
            final_chat_id = body.get('chat_id') or body.get('id')

        print(f"\n💡 [Pipeline] 捕获到的 Chat ID: {final_chat_id}")

        payload = {
            "messages": [[msg['role'], msg['content']] for msg in messages],
            "chat_id": final_chat_id,
            "metadata": metadata,
            "original_body": body
        }

        try:
            response = requests.post(url, json=payload, headers=headers, stream=True)
            response.raise_for_status()
            return response.iter_content(chunk_size=None)
        except Exception as e:
            return f"Error: {e}"