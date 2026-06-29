from __future__ import annotations

import asyncio
import time
from types import SimpleNamespace

from crypto_agent_domain.report.capabilities import (
    CoreInfoChapterMapOutput,
    KnowledgeGraphExtractOutput,
    StructuredInfoExtractOutput,
)
from crypto_agent_domain.report.tools.base import ToolResult
from crypto_agent_domain.report.workflows.report_lifecycle.lifecycle import ReportSession
from crypto_agent_domain.report.workflows.report_lifecycle.services.material_ingestion import (
    MaterialIngestionInput,
    MaterialIngestionService,
)


class FakeLifecycleStore:
    async def upsert_evidence(self, session, evidence):
        session.evidence_index[evidence.evidence_id] = evidence
        return evidence.evidence_id, False, session

    async def save_session(self, session, expected_sequence):
        _ = session
        _ = expected_sequence


class ParallelFakeExecutor:
    def __init__(self) -> None:
        self.starts: dict[str, float] = {}

    async def execute(self, tool_name, raw_args, context):
        _ = raw_args
        _ = context
        if tool_name == "structured_info_extract":
            self.starts[tool_name] = time.perf_counter()
            await asyncio.sleep(0.2)
            return SimpleNamespace(
                result=ToolResult(
                    data=StructuredInfoExtractOutput(
                        merged_info={"系统名称": "并行测试系统"},
                        issues=[],
                    )
                )
            )
        if tool_name == "knowledge_graph_extract":
            self.starts[tool_name] = time.perf_counter()
            await asyncio.sleep(0.2)
            return SimpleNamespace(result=ToolResult(data=KnowledgeGraphExtractOutput()))
        if tool_name == "core_info_chapter_map":
            return SimpleNamespace(result=ToolResult(data=CoreInfoChapterMapOutput(chapter_patch={})))
        raise AssertionError(f"unexpected tool: {tool_name}")


def test_structured_and_kg_extraction_run_in_parallel() -> None:
    async def run() -> None:
        executor = ParallelFakeExecutor()
        service = MaterialIngestionService(
            tool_executor=executor,
            lifecycle_store=FakeLifecycleStore(),
        )
        start = time.perf_counter()
        result = await service.ingest(
            ReportSession(thread_id="chat-1", owner_user_id="user-1"),
            MaterialIngestionInput(
                user_text="并行测试材料",
                existing_files=[{"id": "file-1", "filename": "material.txt"}],
                current_files=[{"id": "file-1", "filename": "material.txt"}],
                text_chunks=["系统名称：并行测试系统。"],
                prompts=[{"path": "system", "prompt": "提取系统名称"}],
                require_structured_extraction=True,
            ),
        )
        elapsed = time.perf_counter() - start

        assert result.status == "succeeded"
        assert abs(executor.starts["structured_info_extract"] - executor.starts["knowledge_graph_extract"]) < 0.1
        assert elapsed < 0.35

    asyncio.run(run())
