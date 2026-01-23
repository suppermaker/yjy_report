from __future__ import annotations
from langgraph.checkpoint.memory import MemorySaver
import logging
from pathlib import Path

from langgraph.constants import END
from langgraph.graph import StateGraph

from crypto_agent.moderation.nodes import (
    MODERATION_GUARD_NODE,
    RESPONSE_BLOCK_NODE,
    RESPONSE_GUARD_NODE,
    attach_moderation_pipeline,
    response_block,
    response_guard,
    response_routing,
)
from crypto_agent.router import RouterState, create_router_node
from crypto_agent.router.sub_agent_registry import SubAgentRegistry

logger = logging.getLogger(__name__)


def _format_sub_agent_table(registry: SubAgentRegistry) -> str:
    headers = ("Name", "Description", "Capabilities")

    def truncate(value: str, max_length: int) -> str:
        if len(value) <= max_length:
            return value
        return value[: max_length - 3].rstrip() + "..."

    max_description_length = 40
    rows = [
        (
            agent.name,
            truncate(agent.description, max_description_length),
            ", ".join(sorted(agent.capabilities)) or "none",
        )
        for agent in registry.values()
    ]
    widths = [len(col) for col in headers]
    for row in rows:
        for idx, value in enumerate(row):
            widths[idx] = max(widths[idx], len(value))

    def render(row: tuple[str, str, str]) -> str:
        return " | ".join(value.ljust(widths[idx]) for idx, value in enumerate(row))

    separator = "-+-".join("-" * width for width in widths)

    lines = [render(headers), separator]
    lines.extend(render(row) for row in rows)
    return "\n".join(lines)


sub_agent_registry = SubAgentRegistry(
    root_path=Path(__file__).parent.parent,
    relative_glob_patterns=("crypto_agent/agents/*/graph.py",),
)

print(_format_sub_agent_table(sub_agent_registry))

builder = StateGraph(RouterState)

attach_moderation_pipeline(builder, allow_node="router")
builder.add_node("router", create_router_node(sub_agent_registry))
builder.add_node(RESPONSE_GUARD_NODE, response_guard)
builder.add_node(RESPONSE_BLOCK_NODE, response_block)
builder.add_conditional_edges(
    RESPONSE_GUARD_NODE,
    response_routing,
    {
        RESPONSE_BLOCK_NODE: RESPONSE_BLOCK_NODE,
        END: END,
    },
)
builder.add_edge(RESPONSE_BLOCK_NODE, END)


def routing_function(state: RouterState) -> str:
    if state.route_target is None:
        return "default"
    return state.route_target


for agent in sub_agent_registry.values():
    builder.add_node(agent.name, agent.agent)
    builder.add_edge(agent.name, RESPONSE_GUARD_NODE)

builder.add_conditional_edges(
    "router",
    routing_function,
    {agent_name: agent_name for agent_name in sub_agent_registry.keys()},
)

builder.set_entry_point(MODERATION_GUARD_NODE)
checkpointer = MemorySaver()
graph = builder.compile(checkpointer = checkpointer)
