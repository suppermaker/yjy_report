from langgraph.graph import StateGraph, END
from .nodes.vision_node import vision_node

# 导入注册器需要的类型
from crypto_agent.types import AgentCapability

# 构建图
builder = StateGraph(dict)
builder.add_node("vision_processor", vision_node)
builder.set_entry_point("vision_processor")
builder.add_edge("vision_processor", END)

# 导出变量
agent = builder.compile()
description = "Specialized agent for image understanding, OCR, and visual analysis. Use this when the user uploads an image or provides base64 image data."
capabilities: set[AgentCapability] = {"research"}