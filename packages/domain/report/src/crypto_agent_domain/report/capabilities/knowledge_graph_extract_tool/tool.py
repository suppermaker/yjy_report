from __future__ import annotations

import asyncio
import json
import logging
from collections.abc import Awaitable, Callable
from typing import Any

from langchain_core.messages import HumanMessage, SystemMessage

from crypto_agent_domain.report.capabilities.structured_info_extract_tool.tool import parse_json_object
from crypto_agent_domain.report.domain.knowledge_graph.candidate import (
    ALLOWED_CANDIDATE_PROPERTIES,
    parse_candidate_extraction,
)
from crypto_agent_domain.report.domain.knowledge_graph.schema import ASSET_RELATIONSHIPS, RELATIONSHIP_TYPES
from crypto_agent_domain.report.integrations import build_default_report_client_provider, retry_model_request
from crypto_agent_domain.report.tools.base import ToolResult
from crypto_agent_domain.report.tools.core.base import BaseTool
from crypto_agent_domain.report.tools.core.context import ToolExecutionContext
from crypto_agent_domain.report.tools.core.enums import ToolExposure

from .types import KnowledgeGraphExtractInput, KnowledgeGraphExtractIssue, KnowledgeGraphExtractOutput

ModelInvokeFunc = Callable[[list[Any]], Awaitable[str]]
LOGGER = logging.getLogger("crypto_agent.report.kg_extract")


class KnowledgeGraphExtractToolImpl(BaseTool[KnowledgeGraphExtractInput, KnowledgeGraphExtractOutput]):
    name = "knowledge_graph_extract"
    description = "Extract schema-bound Neo4j candidate facts from report materials."
    input_model = KnowledgeGraphExtractInput
    output_model = KnowledgeGraphExtractOutput
    exposure = ToolExposure.INTERNAL_ONLY
    is_read_only = True
    is_concurrency_safe = True
    is_destructive = False

    def __init__(self, model_invoke: ModelInvokeFunc | None = None) -> None:
        self._model_invoke = model_invoke

    async def execute(
        self,
        args: KnowledgeGraphExtractInput,
        context: ToolExecutionContext,
    ) -> ToolResult[KnowledgeGraphExtractOutput, ToolExecutionContext]:
        invoke = self._model_invoke or _model_invoke_from_context(context)
        chunks = args.text_chunks[: args.max_chunks] if args.max_chunks else list(args.text_chunks)
        issues: list[KnowledgeGraphExtractIssue] = []
        validation_issues: list[dict[str, Any]] = []
        merged_entities: dict[str, Any] = {}
        merged_relationships: dict[tuple[str, str, str], Any] = {}
        merged_issue_payloads: list[Any] = []
        semaphore = asyncio.Semaphore(2)

        async def extract_chunk(index: int, text: str) -> tuple[dict[str, Any], KnowledgeGraphExtractIssue | None]:
            async with semaphore:
                return await _invoke_candidate_json(invoke, args.system_name, text, index)

        results = await asyncio.gather(*(extract_chunk(index, text) for index, text in enumerate(chunks)))
        for parsed, issue in results:
            if issue is not None:
                issues.append(issue)
                continue
            extraction, candidate_issues = parse_candidate_extraction(parsed)
            validation_issues.extend(candidate_issues)
            for entity in extraction.entities:
                merged_entities[entity.ref] = entity.model_dump(mode="json")
            for relationship in extraction.relationships:
                merged_relationships[(relationship.start_ref, relationship.rel_type, relationship.end_ref)] = relationship.model_dump(mode="json")
            merged_issue_payloads.extend(issue.model_dump(mode="json") for issue in extraction.issues)

        extraction, final_issues = parse_candidate_extraction(
            {
                "entities": list(merged_entities.values()),
                "relationships": list(merged_relationships.values()),
                "issues": merged_issue_payloads,
            }
        )
        validation_issues.extend(final_issues)
        return ToolResult(
            data=KnowledgeGraphExtractOutput(
                extraction=extraction,
                issues=issues,
                validation_issues=validation_issues,
            )
        )

    def format_result(self, args, result, context) -> str:
        _ = args
        _ = context
        data = result.data
        return (
            f"candidate_entities={len(data.extraction.entities)}\n"
            f"candidate_relationships={len(data.extraction.relationships)}\n"
            f"issue_count={len(data.issues) + len(data.validation_issues) + len(data.extraction.issues)}"
        )


async def _invoke_candidate_json(
    invoke: ModelInvokeFunc,
    system_name: str,
    text: str,
    chunk_index: int,
) -> tuple[dict[str, Any], KnowledgeGraphExtractIssue | None]:
    try:
        raw = await retry_model_request(
            lambda: invoke([SystemMessage(content=_kg_extract_prompt(system_name)), HumanMessage(content=text)]),
            operation_name=f"knowledge_graph_extract:chunk:{chunk_index}",
            logger=LOGGER,
        )
    except Exception as exc:
        return {}, KnowledgeGraphExtractIssue(
            stage="kg_extract",
            chunk_index=chunk_index,
            message=f"model_invoke_failed:{exc.__class__.__name__}",
            raw_preview=str(exc)[:300],
        )
    parsed, error = parse_json_object(str(raw))
    if error is not None:
        return {}, KnowledgeGraphExtractIssue(
            stage="kg_extract",
            chunk_index=chunk_index,
            message=error,
            raw_preview=str(raw)[:300],
        )
    return parsed, None


def _kg_extract_prompt(system_name: str) -> str:
    asset_relationships = json.dumps(ASSET_RELATIONSHIPS, ensure_ascii=False, indent=2)
    allowed_properties = json.dumps(
        {label: sorted(properties) for label, properties in ALLOWED_CANDIDATE_PROPERTIES.items()},
        ensure_ascii=False,
        indent=2,
    )
    relationship_types = json.dumps(sorted(RELATIONSHIP_TYPES), ensure_ascii=False)
    return f"""
你是密评报告知识图谱候选事实抽取器。只输出 JSON 对象，不输出 Markdown。

目标系统名称：{system_name or "未明确"}

输出格式必须为：
{{
  "entities": [
    {{"ref":"唯一引用ID", "label":"已有节点标签", "name":"实体名称", "properties":{{}}, "source_text":"原文证据", "confidence":1.0}}
  ],
  "relationships": [
    {{"start_ref":"system 或实体ref", "rel_type":"已有关系类型", "end_ref":"实体ref", "properties":{{}}, "source_text":"原文证据", "confidence":1.0}}
  ],
  "issues": [{{"type":"无法映射原因", "message":"说明", "source_text":"原文"}}]
}}

约束：
1. 只能使用现有节点标签：System、PhysicalEnvironment、PhysicalSecurityFacility、CryptoProduct、Server、NetworkDevice、DatabaseSystem、Middleware、BusinessApplication、ImportantData、ManagementDocument、Person、UserRole、SecurityArea、NetworkLink、CryptoService、CryptoApplication、CryptoAlgorithm、CryptoUsage、SecurityRequirement、ProductType、DataCategory、EvaluationCriterion、ComplianceItem、Finding、Threat。
2. 只能使用已有关系类型：{relationship_types}。
3. 系统节点使用固定引用 ref="system"，不要在 entities 中重复输出 System。
4. 资产归属系统时优先使用这些字段到关系的映射：{asset_relationships}。
5. 关系必须有原文明确证据；没有明确端点或明确证据时不要输出 relationship，改写入 issues。
6. 不允许输出 Cypher，不允许发明 label、relationship type 或属性名。
7. source_text 必须摘录能证明该实体或关系的原文短句。

允许的 properties：{allowed_properties}

核心资产抽取要求：
1. 必须优先抽取部署环境、服务器部署、网络结构、安全区域、密码应用、重要数据中的资产事实。
2. 原文出现 VMware ESXi、Windows Server、Linux、物理服务器、虚拟服务器、应用服务器、数据库服务器、日志审计服务器、加密服务器、监控服务器时，抽取为 Server；系统到服务器使用 HAS_SERVER。
3. 原文出现 MySQL、Oracle、PostgreSQL、SQL Server、数据库管理系统时，抽取为 DatabaseSystem；系统到数据库使用 USES_DATABASE。
4. 原文出现 Apache Tomcat、Nginx、JDK、WebLogic、Redis、Kafka、中间件或运行环境组件时，抽取为 Middleware；系统到中间件使用 HAS_MIDDLEWARE。
5. 原文出现加密网关、签名验签服务器、服务器密码机、加密卡、密码产品、商用密码产品时，抽取为 CryptoProduct；系统到密码产品使用 HAS_CRYPTO_PRODUCT。
6. 原文出现 SM2、SM3、SM4、AES、RSA、SHA-256、国密算法、密码算法时，抽取为 CryptoAlgorithm；若原文明确某产品或应用使用该算法，再建立 USES_ALGORITHM。
7. 原文出现专用机房、机房、UPS、空调、防雷接地等物理运行环境时，抽取为 PhysicalEnvironment；系统到物理环境使用 HAS_PHYSICAL_ENVIRONMENT。
8. 原文出现门禁、IC卡、指纹、视频监控、摄像头、入侵检测、防火墙等安全设施时，抽取为 PhysicalSecurityFacility 或 NetworkDevice；系统到安全设施使用 HAS_SECURITY_FACILITY，系统到网络设备使用 HAS_NETWORK_DEVICE。
9. 原文出现业务数据、日志数据、监控数据、用户身份信息、敏感数据、重要数据时，抽取为 ImportantData；系统到重要数据使用 HAS_IMPORTANT_DATA。
10. 原文明确数据库/中间件/应用部署在服务器，或重要数据存储在数据库/服务器/应用中时，应输出 DEPLOYED_ON、STORED_IN、STORED_ON、BELONGS_TO 关系；端点不明确则不建边。
11. 原文明确密码应用/密码产品保护重要数据或资产时，应输出 PROTECTS_DATA 或 PROTECTS_ASSET；端点不明确则不建边。比如“数据存储加密保护业务数据”应建立 CryptoApplication -> ImportantData 的 PROTECTS_DATA。
12. 原文出现“敏感数据、业务数据、日志数据、监控数据采用/使用某密码应用或算法保护”时，应同时抽取 ImportantData、CryptoApplication、CryptoAlgorithm，并在应用到数据之间建立 PROTECTS_DATA。
13. 对数量描述要拆成有名称的实体；例如“2台数据库服务器”可输出一个名为“数据库服务器”的 Server，并在 properties.quantity 中记录数量。
14. 信息不完整但实体名称和原文证据明确时也要抽取实体；不要因为缺少厂商、型号或证书号而放弃实体。
15. 不要只抽取管理制度、人员、角色；如果同一段同时包含核心资产和管理信息，核心资产必须先进入 entities。
""".strip()


def _model_invoke_from_context(context: ToolExecutionContext) -> ModelInvokeFunc:
    runtime_provider = context.runtime or build_default_report_client_provider()
    model = runtime_provider.build_preprocessor_llm()

    async def invoke(messages: list[Any]) -> str:
        result = await model.ainvoke(messages, config={"callbacks": []})
        return str(result.content)

    return invoke


KnowledgeGraphExtractTool = KnowledgeGraphExtractToolImpl()
KnowledgeGraphExtractToolClass = KnowledgeGraphExtractToolImpl
