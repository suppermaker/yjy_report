from __future__ import annotations

import json
from typing import Any

from crypto_agent_domain.report.tools import (
    DependencyContextTool,
    ImageSessionReadTool,
    KnowledgeGraphTool,
    ToolExecutionContext,
    ToolExecutor,
)
from crypto_agent_domain.report.capabilities.dependency_context_tool.tool import format_dependency_context
from crypto_agent_domain.report.domain.knowledge_graph import format_chapter_context_summary
from crypto_agent_domain.report.domain.score_summary.section_6_risk import format_section_6_text_context

from ..lifecycle import ReportSession
from ..services.planning import require_chapter_schema, slice_chapter_key_info

WRITER_SOURCE_PRIORITY_TEXT = (
    "【信息源优先级】\n"
    "- 优先采用【基本信息】中的结构化抽取、数据收集系统或会话快照字段；这些字段非空时不得被 Neo4j 覆盖。\n"
    "- 【Neo4j知识图谱上下文】只用于补充基本信息中的空字段、资产关系、保护关系、证据和质量标记。\n"
    "- 当两类信息存在差异时，以【基本信息】非空字段为准，并仅把 Neo4j 作为关系证据参考。\n"
)


class WriterContextBuilder:
    def __init__(self, tool_executor: ToolExecutor) -> None:
        self.tool_executor = tool_executor

    async def build(
        self,
        *,
        chapter_id: str,
        session: ReportSession,
        state: dict[str, Any],
        all_data: dict[str, Any],
        dependency_context_cache: dict[tuple[str, ...], str],
        tool_context: ToolExecutionContext,
    ) -> str:
        schema = require_chapter_schema(chapter_id)
        sliced_info = slice_chapter_key_info(state, chapter_id)
        context_parts = [WRITER_SOURCE_PRIORITY_TEXT, f"\n【基本信息】\n{json.dumps(sliced_info, ensure_ascii=False)}\n"]
        kg_result = await self.tool_executor.execute(
            KnowledgeGraphTool.name,
            {"action": "get_chapter_context", "chapter_id": chapter_id},
            tool_context,
        )
        kg_payload = kg_result.result.data
        if kg_payload.kg_status == "queried" and kg_payload.result:
            kg_context_text = format_chapter_context_summary(dict(kg_payload.result))
            if kg_context_text:
                context_parts.append("\n")
                context_parts.append(kg_context_text)

        if chapter_id == "section_6":
            context_parts.append(format_section_6_text_context(all_data))
            return "".join(context_parts)

        if schema.dep_chapters:
            cache_key = tuple(schema.dep_chapters)
            dependency_text = dependency_context_cache.get(cache_key)
            if dependency_text is None:
                if _is_overall_layer_chapter(chapter_id):
                    dependency_text = format_dependency_context(
                        all_data,
                        list(schema.dep_chapters),
                        redacted_dependency_ids={"section_6"},
                    )
                else:
                    dependency_result = await self.tool_executor.execute(
                        DependencyContextTool.name,
                        {
                            "action": "format_context",
                            "generated_data": all_data,
                            "dependency_ids": list(schema.dep_chapters),
                        },
                        tool_context,
                    )
                    dependency_text = dependency_result.result.data.context_text
                dependency_context_cache[cache_key] = dependency_text
            if dependency_text:
                context_parts.append(dependency_text)

        if schema.dep_pictures:
            picture_result = await self.tool_executor.execute(
                ImageSessionReadTool.name,
                {"thread_id": session.thread_id, "picture_vars": list(schema.dep_pictures)},
                tool_context,
            )
            picture_context = picture_result.result.data.context_text
            if picture_context:
                context_parts.append("\n【图片证据说明】\n" + picture_context + "\n")
        return "".join(context_parts)


def _is_overall_layer_chapter(chapter_id: str) -> bool:
    if not chapter_id.startswith("front_overall_3_"):
        return False
    try:
        suffix = int(chapter_id.rsplit("_", 1)[-1])
    except ValueError:
        return False
    return 2 <= suffix <= 9
