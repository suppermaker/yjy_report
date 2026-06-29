from __future__ import annotations

import asyncio

import pytest

from crypto_agent_domain.report.domain.knowledge_graph import (
    KnowledgeGraphNode,
    KnowledgeGraphRelationship,
    build_ingest_plan_from_report_data,
    merge_kg_values,
)
from crypto_agent_domain.report.tools import KnowledgeGraphToolClass, ToolExecutor
from crypto_agent_domain.report.tools.core import ToolExecutionContext, ToolRegistry
from crypto_agent_domain.report.workflows.report_lifecycle.lifecycle import ReportSession
from crypto_agent_domain.report.workflows.report_lifecycle.services.knowledge_graph import (
    GLOBAL_NODE_CONSTRAINT_KEYS,
    KnowledgeGraphQueryInput,
    KnowledgeGraphService,
    _node_match,
)
from crypto_agent_domain.report.workflows.report_lifecycle.services.data_collection import (
    DataCollectionInput,
    DataCollectionService,
)


def test_schema_rejects_unknown_label_and_relationship() -> None:
    with pytest.raises(ValueError):
        KnowledgeGraphNode(
            id="n1",
            labels=["Entity", "UnknownLabel"],
            primary_label="UnknownLabel",
            properties={},
        )

    with pytest.raises(ValueError):
        KnowledgeGraphRelationship(
            start_id="a",
            rel_type="MADE_UP_REL",
            end_id="b",
            properties={},
        )


def test_build_ingest_plan_maps_existing_report_schema_only() -> None:
    plan = build_ingest_plan_from_report_data(
        workspace_id="chat-1",
        thread_id="chat-1",
        owner_user_id="user-1",
        key_info={"系统名称": "政务服务平台", "部署环境": "生产环境"},
        core_info={"bSystemName": "政务服务平台", "bServiceScope": "地市内"},
        system_key_info_chapter2={
            "dSystemAssetPasswordProducts": [
                {
                    "name": "签名验签服务器",
                    "manufacturer": "厂商A",
                    "certificateNumber": "GM001",
                    "algorithm": "SM2、SM3",
                }
            ],
            "dSystemAssetServers": [{"name": "应用服务器", "osVersion": "Linux"}],
        },
        evidence_ids=["ev-1"],
    )

    labels = {node.primary_label for node in plan.nodes}
    relationships = {relationship.rel_type for relationship in plan.relationships}

    assert {"Report", "System", "CryptoProduct", "Server", "Evidence"}.issubset(labels)
    assert {"EVALUATES", "HAS_CRYPTO_PRODUCT", "HAS_SERVER", "HAS_EVIDENCE"}.issubset(relationships)
    assert plan.issues == []


def test_merge_kg_values_only_fills_empty_values() -> None:
    merged = merge_kg_values(
        {
            "系统名称": "数据收集系统名称",
            "部署环境": "",
            "主要功能": "不涉及",
            "嵌套": {"a": "", "b": "已有"},
        },
        {
            "系统名称": "图谱名称",
            "部署环境": "生产",
            "主要功能": "政务服务",
            "嵌套": {"a": "补齐", "b": "覆盖尝试"},
        },
    )

    assert merged["系统名称"] == "数据收集系统名称"
    assert merged["部署环境"] == "生产"
    assert merged["主要功能"] == "政务服务"
    assert merged["嵌套"] == {"a": "补齐", "b": "已有"}


def test_global_dictionary_node_uses_constraint_key_match() -> None:
    node = KnowledgeGraphNode(
        id="chat-1:crypto_algorithm:sm4",
        labels=["Entity", "CryptoAlgorithm"],
        primary_label="CryptoAlgorithm",
        properties={"id": "chat-1:crypto_algorithm:sm4", "name": "SM4"},
    )

    match = _node_match(node)

    assert GLOBAL_NODE_CONSTRAINT_KEYS["CryptoAlgorithm"] == "name"
    assert match["primary_label"] == "CryptoAlgorithm"
    assert match["property_key"] == "name"
    assert match["property_value"] == "SM4"


def test_knowledge_graph_service_rejects_free_or_unknown_action() -> None:
    service = KnowledgeGraphService()
    result = service.query(
        ReportSession(thread_id="chat-1", owner_user_id="user-1"),
        KnowledgeGraphQueryInput(action="MATCH (n) RETURN n"),
    )

    assert result.status == "failed"
    assert result.error_code is not None


def test_knowledge_graph_tool_disabled_without_env() -> None:
    async def run() -> None:
        tool = KnowledgeGraphToolClass(service=KnowledgeGraphService())
        registry = ToolRegistry()
        registry.register(tool)
        executor = ToolExecutor(registry)

        executed = await executor.execute(
            tool.name,
            {"action": "get_generation_context"},
            ToolExecutionContext(thread_id="chat-1", user_id="user-1"),
        )

        assert executed.result.data.status == "succeeded"
        assert executed.result.data.kg_status == "disabled"
        assert "action=get_generation_context" in executed.formatted

    asyncio.run(run())


def test_data_collection_load_generation_fills_empty_fields_from_knowledge_graph() -> None:
    class FakeKnowledgeGraphService:
        def supplement_generation_context(self, session, data):
            _ = session
            supplemented = dict(data)
            supplemented["key_info"] = merge_kg_values(
                supplemented.get("key_info", {}),
                {"系统名称": "图谱系统", "部署环境": "生产环境"},
            )
            return supplemented

    async def run() -> None:
        service = DataCollectionService(knowledge_graph_service=FakeKnowledgeGraphService())
        result = await service.load_for_generation(
            ReportSession(thread_id="chat-1", owner_user_id="user-1"),
            DataCollectionInput(key_info={"系统名称": "数据收集系统", "部署环境": ""}),
        )

        assert result.status == "succeeded"
        assert result.data["key_info"]["系统名称"] == "数据收集系统"
        assert result.data["key_info"]["部署环境"] == "生产环境"

    asyncio.run(run())
