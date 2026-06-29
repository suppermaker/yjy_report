from __future__ import annotations

import asyncio
import json

import pytest

from crypto_agent_domain.report.capabilities.knowledge_graph_extract_tool import KnowledgeGraphExtractToolClass
from crypto_agent_domain.report.domain.knowledge_graph import build_ingest_plan_from_report_data
from crypto_agent_domain.report.domain.knowledge_graph.mapping import _clean_properties
from crypto_agent_domain.report.domain.knowledge_graph.candidate import (
    KnowledgeGraphCandidateEntity,
    KnowledgeGraphCandidateExtraction,
    parse_candidate_extraction,
)
from crypto_agent_domain.report.tools import ToolExecutor
from crypto_agent_domain.report.tools.core import ToolExecutionContext, ToolRegistry


def test_candidate_entity_rejects_unknown_label_and_property() -> None:
    with pytest.raises(ValueError):
        KnowledgeGraphCandidateEntity(
            ref="x",
            label="UnknownLabel",
            name="未知实体",
            properties={},
            source_text="原文明确说明未知实体。",
        )

    with pytest.raises(ValueError):
        KnowledgeGraphCandidateEntity(
            ref="server1",
            label="Server",
            name="应用服务器",
            properties={"made_up_field": "x"},
            source_text="原文明确说明应用服务器。",
        )


def test_parse_candidate_extraction_rejects_unknown_relationship_endpoint() -> None:
    extraction, issues = parse_candidate_extraction(
        {
            "entities": [
                {
                    "ref": "server1",
                    "label": "Server",
                    "name": "应用服务器",
                    "properties": {},
                    "source_text": "应用服务器承载业务应用。",
                }
            ],
            "relationships": [
                {
                    "start_ref": "missing",
                    "rel_type": "DEPLOYED_ON",
                    "end_ref": "server1",
                    "source_text": "业务应用部署在应用服务器。",
                }
            ],
        }
    )

    assert extraction.relationships == []
    assert issues[0]["type"] == "candidate_relationship_unknown_endpoint"


def test_clean_properties_normalizes_values_for_neo4j() -> None:
    cleaned = _clean_properties(
        {
            "plain": "value",
            "number": 1,
            "none": None,
            "primitive_list": ["SM2", "SM3"],
            "nested": {"cpu": "Xeon", "memory": "32GB"},
            "mixed_list": [{"name": "SM4"}, "AES"],
        }
    )

    assert cleaned["plain"] == "value"
    assert cleaned["number"] == 1
    assert "none" not in cleaned
    assert cleaned["primitive_list"] == ["SM2", "SM3"]
    assert cleaned["nested"] == '{"cpu": "Xeon", "memory": "32GB"}'
    assert cleaned["mixed_list"] == '[{"name": "SM4"}, "AES"]'


def test_ingest_plan_merges_candidate_assets_and_relationships() -> None:
    candidate = KnowledgeGraphCandidateExtraction.model_validate(
        {
            "entities": [
                {
                    "ref": "server_app",
                    "label": "Server",
                    "name": "核心应用服务器",
                    "properties": {"model": "Intel Xeon E5-2690 v4", "purpose": "核心应用服务"},
                    "source_text": "1台核心应用服务器（配置：CPU Intel Xeon E5-2690 v4）。",
                },
                {
                    "ref": "db_mysql",
                    "label": "DatabaseSystem",
                    "name": "MySQL 8.0.36",
                    "properties": {"version": "8.0.36", "main_function": "主从架构数据库"},
                    "source_text": "数据库采用MySQL 8.0.36（主从架构）。",
                },
                {
                    "ref": "tomcat",
                    "label": "Middleware",
                    "name": "Apache Tomcat 9.0.85",
                    "properties": {"version": "9.0.85"},
                    "source_text": "中间件采用Apache Tomcat 9.0.85。",
                },
                {
                    "ref": "gateway",
                    "label": "CryptoProduct",
                    "name": "XX商用加密网关V3.0",
                    "properties": {"purpose": "专用加密网关"},
                    "source_text": "通过专用加密网关与上级单位内网实现有限通信。",
                },
                {
                    "ref": "sm4",
                    "label": "CryptoAlgorithm",
                    "name": "SM4",
                    "properties": {"algorithm_type": "对称密码算法"},
                    "source_text": "系统使用SM4算法。",
                },
                {
                    "ref": "room",
                    "label": "PhysicalEnvironment",
                    "name": "专用机房",
                    "properties": {"location": "专用机房"},
                    "source_text": "所有服务器均部署于专用机房。",
                },
                {
                    "ref": "access",
                    "label": "PhysicalSecurityFacility",
                    "name": "指纹+IC卡门禁",
                    "properties": {"model": "指纹+IC卡"},
                    "source_text": "采用指纹+IC卡门禁控制。",
                },
                {
                    "ref": "business_data",
                    "label": "ImportantData",
                    "name": "业务数据",
                    "properties": {"storage_location": "MySQL数据库"},
                    "source_text": "数据库存储业务数据。",
                },
            ],
            "relationships": [
                {"start_ref": "system", "rel_type": "HAS_SERVER", "end_ref": "server_app", "source_text": "共部署6台物理服务器，其中1台核心应用服务器。"},
                {"start_ref": "system", "rel_type": "USES_DATABASE", "end_ref": "db_mysql", "source_text": "数据库采用MySQL 8.0.36。"},
                {"start_ref": "system", "rel_type": "HAS_MIDDLEWARE", "end_ref": "tomcat", "source_text": "中间件采用Apache Tomcat 9.0.85。"},
                {"start_ref": "system", "rel_type": "HAS_CRYPTO_PRODUCT", "end_ref": "gateway", "source_text": "部署专用加密网关。"},
                {"start_ref": "gateway", "rel_type": "USES_ALGORITHM", "end_ref": "sm4", "source_text": "加密网关使用SM4算法。"},
                {"start_ref": "system", "rel_type": "HAS_PHYSICAL_ENVIRONMENT", "end_ref": "room", "source_text": "所有服务器均部署于专用机房。"},
                {"start_ref": "system", "rel_type": "HAS_SECURITY_FACILITY", "end_ref": "access", "source_text": "采用指纹+IC卡门禁控制。"},
                {"start_ref": "system", "rel_type": "HAS_IMPORTANT_DATA", "end_ref": "business_data", "source_text": "数据库存储业务数据。"},
            ],
        }
    )

    plan = build_ingest_plan_from_report_data(
        workspace_id="chat-1",
        thread_id="chat-1",
        owner_user_id="user-1",
        key_info={"系统名称": "XX政务信息管理系统"},
        core_info={},
        system_key_info_chapter2={},
        candidate_extraction=candidate,
    )

    labels = {node.primary_label for node in plan.nodes}
    rel_types = {relationship.rel_type for relationship in plan.relationships}
    assert {
        "Server",
        "DatabaseSystem",
        "Middleware",
        "CryptoProduct",
        "CryptoAlgorithm",
        "PhysicalEnvironment",
        "PhysicalSecurityFacility",
        "ImportantData",
    }.issubset(labels)
    assert {"HAS_SERVER", "USES_DATABASE", "HAS_MIDDLEWARE", "HAS_CRYPTO_PRODUCT", "USES_ALGORITHM"}.issubset(rel_types)
    assert plan.issues == []


def test_knowledge_graph_extract_tool_parses_and_validates_model_output() -> None:
    async def invoke(messages):
        system_prompt = str(messages[0].content)
        assert "核心资产抽取要求" in system_prompt
        assert "MySQL" in system_prompt
        assert "Apache Tomcat" in system_prompt
        assert "CryptoProduct" in system_prompt
        return json.dumps(
            {
                "entities": [
                    {
                        "ref": "server1",
                        "label": "Server",
                        "name": "应用服务器",
                        "properties": {"os_version": "Windows Server 2019"},
                        "source_text": "操作系统为Windows Server 2019。",
                    }
                ],
                "relationships": [
                    {
                        "start_ref": "system",
                        "rel_type": "HAS_SERVER",
                        "end_ref": "server1",
                        "source_text": "系统部署1台应用服务器。",
                    }
                ],
                "issues": [],
            },
            ensure_ascii=False,
        )

    async def run() -> None:
        registry = ToolRegistry()
        tool = KnowledgeGraphExtractToolClass(model_invoke=invoke)
        registry.register(tool)
        executed = await ToolExecutor(registry).execute(
            tool.name,
            {"text_chunks": ["系统部署1台应用服务器，操作系统为Windows Server 2019。"]},
            ToolExecutionContext(thread_id="chat-1", user_id="user-1"),
        )
        assert len(executed.result.data.extraction.entities) == 1
        assert len(executed.result.data.extraction.relationships) == 1
        assert executed.result.data.validation_issues == []

    asyncio.run(run())


def test_knowledge_graph_extract_tool_accepts_core_asset_candidate_set() -> None:
    async def invoke(messages):
        system_prompt = str(messages[0].content)
        assert "properties.quantity" in system_prompt
        assert "DEPLOYED_ON" in system_prompt
        assert "PROTECTS_DATA" in system_prompt
        return json.dumps(
            {
                "entities": [
                    {
                        "ref": "vmware",
                        "label": "Middleware",
                        "name": "VMware ESXi 7.0",
                        "properties": {"version": "7.0", "main_function": "虚拟化平台"},
                        "source_text": "底层采用VMware ESXi 7.0虚拟化平台。",
                    },
                    {
                        "ref": "mysql",
                        "label": "DatabaseSystem",
                        "name": "MySQL 8.0.36",
                        "properties": {"version": "8.0.36", "main_function": "主从架构数据库"},
                        "source_text": "数据库采用MySQL 8.0.36（主从架构）。",
                    },
                    {
                        "ref": "tomcat",
                        "label": "Middleware",
                        "name": "Apache Tomcat 9.0.85",
                        "properties": {"version": "9.0.85"},
                        "source_text": "中间件采用Apache Tomcat 9.0.85。",
                    },
                    {
                        "ref": "db_server",
                        "label": "Server",
                        "name": "数据库服务器",
                        "properties": {"quantity": "2", "purpose": "数据冗余备份"},
                        "source_text": "2台数据库服务器（主从架构，实现数据冗余备份）。",
                    },
                    {
                        "ref": "crypto_card",
                        "label": "CryptoProduct",
                        "name": "专用加密卡",
                        "properties": {"purpose": "加密服务器密码运算"},
                        "source_text": "1台加密服务器，搭载专用加密卡。",
                    },
                    {
                        "ref": "sm4",
                        "label": "CryptoAlgorithm",
                        "name": "SM4",
                        "properties": {"algorithm_type": "对称密码算法"},
                        "source_text": "采用SM4算法进行数据加密。",
                    },
                    {
                        "ref": "machine_room",
                        "label": "PhysicalEnvironment",
                        "name": "专用机房",
                        "properties": {"location": "专用机房"},
                        "source_text": "所有服务器均部署于专用机房。",
                    },
                    {
                        "ref": "access_control",
                        "label": "PhysicalSecurityFacility",
                        "name": "指纹+IC卡门禁",
                        "properties": {"model": "指纹+IC卡"},
                        "source_text": "机房采用指纹+IC卡门禁。",
                    },
                    {
                        "ref": "business_data",
                        "label": "ImportantData",
                        "name": "业务数据",
                        "properties": {"storage_location": "MySQL数据库"},
                        "source_text": "MySQL数据库存储业务数据。",
                    },
                ],
                "relationships": [
                    {"start_ref": "system", "rel_type": "HAS_MIDDLEWARE", "end_ref": "vmware", "source_text": "底层采用VMware ESXi 7.0虚拟化平台。"},
                    {"start_ref": "system", "rel_type": "USES_DATABASE", "end_ref": "mysql", "source_text": "数据库采用MySQL 8.0.36。"},
                    {"start_ref": "system", "rel_type": "HAS_MIDDLEWARE", "end_ref": "tomcat", "source_text": "中间件采用Apache Tomcat 9.0.85。"},
                    {"start_ref": "system", "rel_type": "HAS_SERVER", "end_ref": "db_server", "source_text": "2台数据库服务器（主从架构）。"},
                    {"start_ref": "system", "rel_type": "HAS_CRYPTO_PRODUCT", "end_ref": "crypto_card", "source_text": "加密服务器搭载专用加密卡。"},
                    {"start_ref": "crypto_card", "rel_type": "USES_ALGORITHM", "end_ref": "sm4", "source_text": "专用加密卡采用SM4算法进行数据加密。"},
                    {"start_ref": "system", "rel_type": "HAS_PHYSICAL_ENVIRONMENT", "end_ref": "machine_room", "source_text": "所有服务器均部署于专用机房。"},
                    {"start_ref": "system", "rel_type": "HAS_SECURITY_FACILITY", "end_ref": "access_control", "source_text": "机房采用指纹+IC卡门禁。"},
                    {"start_ref": "system", "rel_type": "HAS_IMPORTANT_DATA", "end_ref": "business_data", "source_text": "MySQL数据库存储业务数据。"},
                ],
                "issues": [],
            },
            ensure_ascii=False,
        )

    async def run() -> None:
        registry = ToolRegistry()
        tool = KnowledgeGraphExtractToolClass(model_invoke=invoke)
        registry.register(tool)
        executed = await ToolExecutor(registry).execute(
            tool.name,
            {
                "text_chunks": [
                    "系统部署于VMware ESXi 7.0，数据库采用MySQL 8.0.36，中间件采用Apache Tomcat 9.0.85，"
                    "2台数据库服务器实现数据冗余备份，加密服务器搭载专用加密卡，采用SM4算法，"
                    "所有服务器部署于专用机房，机房采用指纹+IC卡门禁，MySQL数据库存储业务数据。"
                ]
            },
            ToolExecutionContext(thread_id="chat-1", user_id="user-1"),
        )
        labels = {entity.label for entity in executed.result.data.extraction.entities}
        rel_types = {relationship.rel_type for relationship in executed.result.data.extraction.relationships}
        assert {"Server", "DatabaseSystem", "Middleware", "CryptoProduct", "CryptoAlgorithm", "PhysicalEnvironment", "PhysicalSecurityFacility", "ImportantData"}.issubset(labels)
        assert {"HAS_SERVER", "USES_DATABASE", "HAS_MIDDLEWARE", "HAS_CRYPTO_PRODUCT", "USES_ALGORITHM", "HAS_PHYSICAL_ENVIRONMENT", "HAS_SECURITY_FACILITY", "HAS_IMPORTANT_DATA"}.issubset(rel_types)
        assert executed.result.data.validation_issues == []

    asyncio.run(run())
