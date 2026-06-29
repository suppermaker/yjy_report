from __future__ import annotations

import asyncio
from typing import Any

from crypto_agent_domain.report.tools import KnowledgeGraphToolClass, ToolExecutor
from crypto_agent_domain.report.tools.core import ToolExecutionContext, ToolRegistry
from crypto_agent_domain.report.tools.base import ToolResult
from crypto_agent_domain.report.capabilities.knowledge_graph_tool.types import (
    KnowledgeGraphToolInput,
    KnowledgeGraphToolOutput,
)
from crypto_agent_domain.report.workflows.report_lifecycle.lifecycle import ReportSession
from crypto_agent_domain.report.workflows.report_lifecycle.writer.context_builder import WriterContextBuilder


class FakeKnowledgeGraphTool(KnowledgeGraphToolClass):
    async def execute(
        self,
        args: KnowledgeGraphToolInput,
        context: ToolExecutionContext,
    ) -> ToolResult[KnowledgeGraphToolOutput, ToolExecutionContext]:
        _ = context
        return ToolResult(
            data=KnowledgeGraphToolOutput(
                status="succeeded",
                kg_status="queried",
                result={"chapter_id": args.chapter_id, "system": {"name": "政务服务平台"}},
            )
        )


def test_writer_context_builder_prefetches_knowledge_graph_context() -> None:
    async def run() -> None:
        registry = ToolRegistry()
        registry.register(FakeKnowledgeGraphTool())
        builder = WriterContextBuilder(ToolExecutor(registry))

        context = await builder.build(
            chapter_id="section_2_1",
            session=ReportSession(thread_id="chat-1", owner_user_id="user-1"),
            state={"key_info_chapter": {"section_2_1": {"系统名称": "已有系统"}}},
            all_data={},
            dependency_context_cache={},
            tool_context=ToolExecutionContext(thread_id="chat-1", user_id="user-1"),
        )

        assert "【Neo4j知识图谱上下文】" in context
        assert "政务服务平台" in context

    asyncio.run(run())
