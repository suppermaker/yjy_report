import os
from operator import itemgetter
from typing import Annotated, Literal

import torch
from langchain.prompts import PromptTemplate
from langchain.tools import tool
from langchain_core.documents import Document
from langchain_core.messages import RemoveMessage
from langchain_core.runnables import RunnableConfig, RunnablePassthrough
from langchain_milvus import Milvus
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.prebuilt import InjectedState
from langgraph.types import Command

from agents.pqc_agent.prompts.loc import get_task_instruction
from models.embedding import qwen3_embedding_0___6b
from models.rerank import qwen3_reranker_0___6b
from toolkits.code_search.plugins.location_tools.repo_ops.repo_ops import (
    set_current_issue,
)


milvus_retriever = Milvus(
    embedding_function=qwen3_embedding_0___6b.model,
    collection_name="pqc",
    connection_args={"uri": os.environ["MILVUS_URI"]},
).as_retriever(search_type="similarity", search_kwargs={"k": 20})


recall_prompt_template = PromptTemplate.from_template(
    """
你是一个后量子加密算法专家，根据以下文档内容，结合用户需求提炼实现路径:
输出完成后，请一定调用 `transfer_to_coding_agent` 工具来移交控制权。

{docs}

找出实现需求需要的模块，提炼总结其用法，直到你认为信息足够实现该需求，推荐至少给出五个模块。 按以下格式输出，不要包含其他任何解释，注意 <thinking> 标签无需闭合。输出完成后，调用 `transfer_to_coding_agent` 工具来移交控制权。

<thinking>

规划阶段...

## 用户需求

[用户需求描述]

## 参考模块

### [模块名称1]

- 功能描述: [精简描述]
- 与需求相关性: [说明]
- 用法示例: [简要用法]（如果需要使用的是某种安全基础算术运算，使用重载运算符而不是原函数表示）
- 模块路径: [源代码文件路径]

### [模块名称2]
...


## 推荐实现路径
1. [第一步]
2. [第二步]
...

进入代码生成阶段...

规划完成，调用`transfer_to_coding_agent`工具。
"""
)


def grade_doc(query: str, doc: Document) -> float:
    inputs = qwen3_reranker_0___6b.tokenizer(
        query,
        doc.page_content,
        truncation="only_second",
        max_length=4096,
        padding="max_length",
        return_tensors="pt",
    ).to(qwen3_reranker_0___6b.model.device)

    with torch.no_grad():
        outputs = qwen3_reranker_0___6b.model(**inputs)
        score = outputs.logits[0, -1, 0].item()
        return score


def rerank(inputs) -> list[Document]:
    print(inputs)
    keywords = inputs["keywords"]
    docs = inputs["docs"]
    k = inputs.get("k", 15)

    try:
        scored_docs = [
            (grade_doc(keywords, doc), doc) for doc in docs if doc.page_content.strip()
        ]
        scored_docs.sort(key=itemgetter(0), reverse=True)
        return [doc for (_, doc) in scored_docs[:k]]
    except Exception as e:
        print(f"重排序过程中出错: {str(e)}")
        return docs[:k]


def format_docs(docs: list[Document]) -> str:
    return "\n\n".join([doc.page_content for doc in docs])


@tool
def recall(keywords: str):
    """
    Search for relevant documents in the vector database and return the top k results.
    Args:
        keywords: The keywords to search for.
    Returns:
        A list of documents that are relevant to the query.
    """
    chain = (
        RunnablePassthrough.assign(
            docs=itemgetter("keywords") | milvus_retriever.with_fallbacks([])
        )
        | rerank
        | format_docs
        | recall_prompt_template
    )

    return chain.invoke({"keywords": keywords, "k": 15})


@tool
def transfer_to_coding_agent(
    state: Annotated[dict, InjectedState], config: RunnableConfig
) -> Command[Literal["coding_agent"]]:
    """Transfer to coding_agent."""
    index_path = os.environ.get("INDEX_PATH")
    repo_name = config.get("configurable", {}).get("repo_name", "liboqs-python")
    os.environ["GRAPH_INDEX_DIR"] = f"{index_path}/index/graph_index_v2.3"
    os.environ["BM25_INDEX_DIR"] = f"{index_path}/index/BM25_index"

    custom_instance = {
        "instance_id": repo_name,
        "repo": repo_name,
        "base_commit": "main",
        "problem_statement": state["messages"][-1].content,
        "patch": "",
    }

    print(f"正在初始化仓库上下文: {repo_name}")
    set_current_issue(instance_data=custom_instance)

    messages = [
        {
            "role": "user",
            "content": get_task_instruction(
                custom_instance, include_pr=True, include_hint=True
            ),
        }
    ]

    return Command(
        goto="coding_agent",
        update={"messages": [RemoveMessage(id=REMOVE_ALL_MESSAGES), *messages]},
        graph=Command.PARENT,
    )
