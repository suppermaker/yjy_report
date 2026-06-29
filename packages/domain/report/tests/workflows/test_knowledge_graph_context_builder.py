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
                result={
                    "chapter_id": args.chapter_id,
                    "context_keys": ["system", "assets", "crypto", "data_protection"],
                    "system": {"name": "政务服务平台"},
                    "assets": {
                        "servers": [{"id": "server-1", "name": "应用服务器"}],
                        "databases": [{"id": "db-1", "name": "MySQL数据库"}],
                    },
                    "crypto_products": [
                        {
                            "id": "product-1",
                            "name": "签名验签服务器",
                            "algorithms": [{"name": "SM2"}],
                        }
                    ],
                    "crypto_applications": [
                        {
                            "id": "app-1",
                            "name": "数据存储加密",
                            "protected_data": [{"id": "data-1", "name": "业务数据"}],
                        }
                    ],
                    "data_protection": {
                        "nodes": [{"id": "app-1", "name": "数据存储加密"}, {"id": "data-1", "name": "业务数据"}],
                        "relationships": [
                            {
                                "type": "PROTECTS_DATA",
                                "start_id": "app-1",
                                "end_id": "data-1",
                                "source_text": "数据存储加密保护业务数据",
                            }
                        ],
                    },
                },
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
            state={
                "key_info": {"主要功能": "结构化抽取的主要功能", "部署环境": "结构化抽取的部署环境"},
                "key_info_chapter": {"section_2_1": {"系统名称": "已有系统"}},
            },
            all_data={},
            dependency_context_cache={},
            tool_context=ToolExecutionContext(thread_id="chat-1", user_id="user-1"),
        )

        assert "【信息源优先级】" in context
        assert "基本信息】中的结构化抽取、数据收集系统或会话快照字段" in context
        assert "这些字段非空时不得被 Neo4j 覆盖" in context
        assert "【基本信息】" in context
        assert "已有系统" in context
        assert "结构化抽取的主要功能" in context
        assert "结构化抽取的部署环境" in context
        assert "【Neo4j知识图谱上下文】" in context
        assert "政务服务平台" in context
        assert "【资产事实】" in context
        assert "服务器：应用服务器" in context
        assert "数据库：MySQL数据库" in context
        assert "【密码能力事实】" in context
        assert "签名验签服务器" in context
        assert "算法=SM2" in context
        assert "【保护关系事实】" in context
        assert "数据存储加密 -[PROTECTS_DATA]-> 业务数据" in context
        assert '"system"' not in context

    asyncio.run(run())


def test_writer_context_builder_keeps_extracted_fields_and_chapter2_kg_patch() -> None:
    async def run() -> None:
        registry = ToolRegistry()
        registry.register(FakeKnowledgeGraphTool())
        builder = WriterContextBuilder(ToolExecutor(registry))

        context = await builder.build(
            chapter_id="section_2_4_4",
            session=ReportSession(thread_id="chat-1", owner_user_id="user-1"),
            state={
                "key_info": {"服务器部署": "结构化抽取的服务器部署", "部署环境": "结构化抽取的部署环境"},
                "system_key_info_chapter2": {
                    "section_2_4_4": {"dSystemAssetServers": [{"name": "KG补全的应用服务器"}]}
                },
            },
            all_data={},
            dependency_context_cache={},
            tool_context=ToolExecutionContext(thread_id="chat-1", user_id="user-1"),
        )

        assert "结构化抽取的服务器部署" in context
        assert "结构化抽取的部署环境" in context
        assert "KG补全的应用服务器" in context

    asyncio.run(run())
