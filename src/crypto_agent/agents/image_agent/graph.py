from typing import Annotated, List, Dict, Any, TypedDict
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from .nodes.vision_node import vision_node
from ...types import AgentCapability


# 1. State 定义
# 不需要 Reducer，因为 vision_node 每次都读全量，直接覆盖即可
class VisionState(TypedDict):
    messages: Annotated[List[Any], add_messages]

# 2. 构建图
builder = StateGraph(VisionState)
builder.add_node("vision_processor", vision_node)
builder.set_entry_point("vision_processor")
builder.add_edge("vision_processor", END)

# 3. 编译
# 这一步什么参数都不用传，纯内存运行，存储全靠 vision_node 自己写文件
agent = builder.compile()
description = "Image Analysis Agent"
capabilities: set[AgentCapability] = {"research"}
