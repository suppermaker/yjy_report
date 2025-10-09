import os

from langchain_litellm import ChatLiteLLM
from langgraph.prebuilt import create_react_agent

from agents.mpc_agent.planning.prompts import prompt_common
from agents.mpc_agent.planning.tools import recall, transfer_to_coding_agent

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
