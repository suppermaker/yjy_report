import os

from langchain_litellm import ChatLiteLLM
from langgraph.prebuilt import create_react_agent

from agents.security_proof_agent import prompt

agent = create_react_agent(
    model=ChatLiteLLM(
        model="hosted_vllm/qwen3-next-80b-a3b-instruct",
        api_base=os.getenv("VLLM_BASE_URL"),
        api_key=os.getenv("VLLM_API_KEY", ""),
    ),
    tools=[],
    prompt=prompt.system_prompt,
    name="UC Security Proof Expert",
)
