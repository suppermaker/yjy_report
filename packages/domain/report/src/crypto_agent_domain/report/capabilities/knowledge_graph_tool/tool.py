from __future__ import annotations

from crypto_agent_domain.report.tools.base import ToolResult
from crypto_agent_domain.report.tools.core.base import BaseTool
from crypto_agent_domain.report.tools.core.context import ToolExecutionContext
from crypto_agent_domain.report.tools.core.enums import ToolExposure

from .types import KnowledgeGraphToolInput, KnowledgeGraphToolOutput


class KnowledgeGraphToolImpl(BaseTool[KnowledgeGraphToolInput, KnowledgeGraphToolOutput]):
    name = "knowledge_graph_query"
    description = "Run controlled Neo4j knowledge graph query actions for report generation."
    input_model = KnowledgeGraphToolInput
    output_model = KnowledgeGraphToolOutput
    exposure = ToolExposure.INTERNAL_ONLY
    is_read_only = True
    is_concurrency_safe = True
    is_destructive = False

    def __init__(self, service=None) -> None:
        self.service = service

    async def execute(
        self,
        args: KnowledgeGraphToolInput,
        context: ToolExecutionContext,
    ) -> ToolResult[KnowledgeGraphToolOutput, ToolExecutionContext]:
        from crypto_agent_domain.report.workflows.report_lifecycle.lifecycle.types import ReportSession
        from crypto_agent_domain.report.workflows.report_lifecycle.services.knowledge_graph import (
            KnowledgeGraphQueryInput,
            KnowledgeGraphService,
        )

        if self.service is None:
            self.service = KnowledgeGraphService()
        service = self.service
        session = ReportSession(
            thread_id=context.thread_id or args.workspace_id or "unknown_thread",
            owner_user_id=context.user_id or "unknown_user",
        )
        result = service.query(
            session,
            KnowledgeGraphQueryInput(
                action=args.action,
                workspace_id=args.workspace_id,
                report_id=args.report_id,
                system_id=args.system_id,
                chapter_id=args.chapter_id,
                query=args.query,
            ),
        )
        return ToolResult(
            data=KnowledgeGraphToolOutput(
                status=result.status,
                kg_status=str(result.data.get("kg_status") or ""),
                result=dict(result.data.get("result") or {}),
                message=result.message,
            )
        )

    def format_result(self, args, result, context) -> str:
        _ = context
        payload = result.data
        return f"action={args.action}\nstatus={payload.status}\nkg_status={payload.kg_status}"


KnowledgeGraphTool = KnowledgeGraphToolImpl()
KnowledgeGraphToolClass = KnowledgeGraphToolImpl
