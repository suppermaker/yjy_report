from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from typing import Any
import logging

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import ValidationError

from crypto_agent_domain.report.capabilities.structured_info_extract_tool.tool import parse_json_object
from crypto_agent_domain.report.domain.knowledge_graph.candidate import parse_candidate_extraction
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
