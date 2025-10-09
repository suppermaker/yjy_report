import os

from langchain_litellm import ChatLiteLLM
from langgraph.prebuilt import create_react_agent

from agents.tc_agent.planning.prompts import prompt_common
from agents.tc_agent.planning.tools import recall, transfer_to_coding_agent

planning_agent = create_react_agent(
    model=ChatLiteLLM(  # 这个语言模型被配置为与 OpenAI API 进行交互，用于聊天和代码生成。
        model="hosted_vllm/qwen3-next-80b-a3b-instruct",
        api_base=os.getenv("VLLM_BASE_URL"),
        api_key=os.getenv("VLLM_API_KEY", ''),
        streaming=True
    ),
    api_key=os.getenv("VLLM_API_KEY", ''),
        tools=[recall, transfer_to_coding_agent],
        prompt=prompt_common
    )