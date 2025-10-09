from typing import Annotated

from langgraph.graph import StateGraph, add_messages
from pydantic import BaseModel

from agents.mpc_agent.coding.graph import coding_agent
from agents.mpc_agent.planning.graph import planning_agent

class State(BaseModel):
    messages: Annotated[list, add_messages]

builder = StateGraph(State)
builder.add_node("planning_agent", planning_agent)
builder.add_node("coding_agent", coding_agent)
builder.set_entry_point("planning_agent")

agent = builder.compile(name="Secure Multi-Party Computation Code Implementation Expert")
