import os



from dotenv import load_dotenv
from langchain_litellm import ChatLiteLLM

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.prebuilt import create_react_agent, ToolNode

import pathlib
import sys
sys.path.append(str(pathlib.Path(__file__).parent))

from agents.dp_agent.coding.tools import skip_tool, finish, \
    sync_run_python_interpreter
from toolkits.code_search import explore_tree_structure, search_code_snippets, get_entity_contents


load_dotenv(override=True)
checkpointer = InMemorySaver()
coding_agent = create_react_agent(
        model=ChatLiteLLM(
            model="hosted_vllm/qwen3-next-80b-a3b-instruct",
            api_base=os.getenv("VLLM_BASE_URL"),
            api_key=os.getenv("VLLM_API_KEY",''),
            streaming=True,
        ),
        tools=ToolNode([explore_tree_structure,search_code_snippets,get_entity_contents, skip_tool, finish, sync_run_python_interpreter]),
        checkpointer=checkpointer,
        prompt="""You are a helpful assistant that can interact with a computer to solve tasks.
<IMPORTANT>
* If user provides a path, you should NOT assume it's relative to the current working directory. Instead, you should explore the file system to find the file before working on it.
</IMPORTANT>
"""
    )


