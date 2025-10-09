import os

from langchain_litellm import ChatLiteLLM
from langgraph.prebuilt import create_react_agent

from router.tools import route

agent_router = create_react_agent(
    model=ChatLiteLLM(
        model="hosted_vllm/qwen3-next-80b-a3b-instruct",
        api_base=os.getenv("VLLM_BASE_URL"),
        api_key=os.getenv("VLLM_API_KEY",''),
        streaming=True
    ),
        tools=[route],
        prompt="我是由西安电子科技大学NSS实验室研发的玄知密码大模型，擅长处理密码学相关问题。有什么需要我帮忙的吗？"
    )
