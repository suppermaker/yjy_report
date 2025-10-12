import os
from typing import Annotated, Literal

from langchain.tools import tool
from langchain_core.messages import RemoveMessage
from langchain_core.runnables import RunnableConfig
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_milvus import Milvus
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.prebuilt import InjectedState
from langgraph.types import Command
from transformers import AutoModelForCausalLM, AutoTokenizer
import torch
from dotenv import load_dotenv
import pathlib

import sys

sys.path.append(str(pathlib.Path(__file__).parent.parent.parent))
from agents.dp_agent.coding.utils.utils import get_task_instruction
from agents.dp_agent.planning.prompts import prompt_recall
from models.embedding import qwen3_embedding_0___6b
from models.rerank import qwen3_reranker_0___6b
from toolkits.code_search.plugins.location_tools.repo_ops.repo_ops import set_current_issue

# ----------------- 初始化设置 -----------------
load_dotenv(override=True)
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com/'
MILVUS_URI = os.environ['MILVUS_URI']
COLLECTION_NAME = "dp"
vector_db = Milvus(
    embedding_function=qwen3_embedding_0___6b.model,
    collection_name=COLLECTION_NAME,
    connection_args={"uri": MILVUS_URI},
)


# ----------------- 查询函数 -----------------
@tool
def recall(keywords: str):
    """
    Search for relevant documents in the vector database and return the top k results.
    Args:
        keywords: The keywords to search for.
    Returns:
        A list of documents that are relevant to the query.
    """
    try:
        # 第一步：向量检索
        retrieved_docs = vector_db.similarity_search(keywords, k=20)
        if not retrieved_docs:
            return []

        # 第二步：重排序
        scored_docs = []
        for doc in retrieved_docs:
            if not doc.page_content.strip():
                continue

            inputs = qwen3_reranker_0___6b.tokenizer(
                keywords,
                doc.page_content,
                truncation='only_second',
                max_length=4096,
                padding='max_length',
                return_tensors="pt"
            ).to(qwen3_reranker_0___6b.model.device)

            with torch.no_grad():
                outputs = qwen3_reranker_0___6b.model(**inputs)
                score = outputs.logits[0, -1, 0].item()

            scored_docs.append((score, doc))

        # 按分数排序并返回前k个结果
        scored_docs.sort(key=lambda x: x[0], reverse=True)

        return str([doc for (score, doc) in scored_docs[:15]]) + prompt_recall

    except Exception as e:
        print(f"检索过程中出错: {str(e)}")
        return retrieved_docs[:15] if retrieved_docs else []


# # ----------------- 示例查询 -----------------
# if __name__ == "__main__":
#     query = "用户需求\n实现两方半诚实CS模型下的神经网络推理"
#     results = recall(query)
#
#     print(f"查询: '{query}'")
#     for i, doc in enumerate(results):
#         print(f"\n结果 {i + 1}:")
#         print(f"来源文件: {doc.metadata.get('source', '未知')}")
#         print(f"内容: {doc.page_content[:200]}...")  # 只打印前200字符避免输出过长


@tool
def transfer_to_coding_agent(state: Annotated[dict, InjectedState], config: RunnableConfig) -> Command[
    Literal["coding_agent"]]:
    """Transfer to coding_agent."""
    INDEX_PATH = os.environ.get("INDEX_PATH")
    repo_name = config.get("configurable", {}).get("repo_name", "opacus")
    os.environ['GRAPH_INDEX_DIR'] = f'{INDEX_PATH}/index/graph_index_v2.3'
    os.environ['BM25_INDEX_DIR'] = f'{INDEX_PATH}/index/BM25_index'

    custom_instance = {
        'instance_id': repo_name,
        'repo': repo_name,
        'base_commit': 'main',
        'problem_statement': state["messages"][-1].content,
        'patch': ''
    }

    print(f"正在初始化仓库上下文: {repo_name}")
    set_current_issue(instance_data=custom_instance)

    messages = [
        {
            "role": "user",
            "content": get_task_instruction(custom_instance, include_pr=True, include_hint=True),
        }
    ]

    return Command(
        goto="coding_agent",
        update={"messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES), *messages]},
        graph=Command.PARENT,
    )
