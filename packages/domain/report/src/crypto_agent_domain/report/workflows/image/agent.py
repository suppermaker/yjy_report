from deepagents import create_deep_agent
from deepagents.middleware import SkillsMiddleware
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver
from crypto_agent_core.interfaces.agents import DomainAgent

from typing import Annotated, List, Dict, Any
from typing_extensions import TypedDict
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from .nodes.vision_node import vision_node
from ...state import ReportState

name = "IMAGE Agent"
description = "Image Analysis Agent"
memory = MemorySaver()

builder = StateGraph(ReportState)
builder.add_node("vision_processor", vision_node)
builder.set_entry_point("vision_processor")
builder.add_edge("vision_processor", END)

agent = builder.compile(
    checkpointer=memory,  # 使用传入的checkpointer
    name="Image Analysis Agent"
)
