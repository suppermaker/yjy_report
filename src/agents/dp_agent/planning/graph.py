import os

# # 禁用LiteLLM的向量存储功能
# os.environ.setdefault("LITELLM_USE_VERTEXAI", "False")
# os.environ.setdefault("LITELLM_USE_AZURE", "False")
# os.environ.setdefault("LITELLM_USE_OPENAI", "False")
# os.environ.setdefault("LITELLM_DROP_PARAMS", "True")
from agents.dp_agent.planning.prompts import prompt_common
from agents.dp_agent.planning.tools import recall, transfer_to_coding_agent

from langgraph.prebuilt import create_react_agent
from langchain_litellm import ChatLiteLLM

from dotenv import load_dotenv
load_dotenv(override=True)

planning_agent = create_react_agent(
        model=ChatLiteLLM(
            model="hosted_vllm/qwen3-next-80b-a3b-instruct",
            api_base=os.getenv("VLLM_BASE_URL"),
            api_key=os.getenv("VLLM_API_KEY", ''),
            streaming=True
        ),
        tools=[recall, transfer_to_coding_agent],
        prompt=prompt_common
    )
