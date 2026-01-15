from typing import List, Union, Generator, Iterator

import requests
from pydantic import BaseModel, Field


class Pipeline:
    class Valves(BaseModel):
        BACKEND_URL: str = Field(default="http://172.18.12.6:8006")

    def __init__(self):
        self.valves = self.Valves()
        self.id = "LangGraph Agent (Stream)_zxe"
        self.name = "LangGraph Agent (Stream)_zxe"

    async def on_startup(self):
        print(f"on_startup: {__name__}")
        pass

    async def on_shutdown(self):
        print(f"on_shutdown: {__name__}")
        pass

    def pipe(
            self, user_message: str, model_id: str, messages: List[dict], body: dict
    ) -> Union[str, Generator, Iterator]:
        url = f'{self.valves.BACKEND_URL}/openwebui-pipelines/api/stream'
        headers = {
            'accept': 'application/json',
            'Content-Type': 'application/json'
        }
        data = {
            "messages": [[msg['role'], msg['content']] for msg in messages]
        }
        print("data", data)

        response = requests.post(url, json=data, headers=headers, stream=True)

        response.raise_for_status()

        return response.iter_content(chunk_size=None)
