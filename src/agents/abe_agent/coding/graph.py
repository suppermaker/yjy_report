import os

from langchain_litellm import ChatLiteLLM

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.prebuilt import create_react_agent, ToolNode

from agents.abe_agent.coding.tools import skip_tool, finish, \
    sync_run_python_interpreter
from toolkits.code_search import explore_tree_structure, search_code_snippets, get_entity_contents

# os.environ["HTTPS_PROXY"] = "http://127.0.0.1:7897"
# os.environ["HTTP_PROXY"] = "http://127.0.0.1:7897"

#设置代理
checkpointer = InMemorySaver()   #创建了一个内存检查点实例，用于保存代理的状态。
coding_agent = create_react_agent(   #这是一个智能体（Agent），它会与计算机交互并执行任务。
        model=ChatLiteLLM(     #这个语言模型被配置为与 OpenAI API 进行交互，用于聊天和代码生成。
            model="hosted_vllm/qwen3-next-80b-a3b-instruct",
            api_base=os.getenv("VLLM_BASE_URL"),
            api_key=os.getenv("VLLM_API_KEY", ''),
            streaming=True,
        ),
        tools=ToolNode([explore_tree_structure,search_code_snippets,get_entity_contents, skip_tool, finish, sync_run_python_interpreter]), 
        checkpointer=checkpointer,
        prompt="""You are a helpful assistant that can interact with a computer to solve tasks.
<IMPORTANT>
* If user provides a path, you should NOT assume it's relative to the current working directory. Instead, you should explore the file system to find the file before working on it.
</IMPORTANT>
* Always follow the ABE_RULE from prompts.py when reasoning about encryption or decryption.
"""
    )