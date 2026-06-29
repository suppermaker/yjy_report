from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from crypto_agent_domain.report.tools import (
    DependencyContextTool,
    ImageSessionReadTool,
    ScoreSummaryTool,
    ToolExecutor,
    ToolRegistry,
    WriterArtifactStoreTool,
)
from crypto_agent_domain.report.tools.core import ToolExecutionContext
from crypto_agent_domain.report.tools.report_tools.image_session_read_tool import default_image_session_dir
from crypto_agent_domain.report.tools.report_tools.writer_artifact_store_tool import default_writer_output_dir
from crypto_agent_domain.report.tools.sessions import FileSessionStore, image_session_key
from crypto_agent_domain.report.workflows.report_generation.writer import tools as writer_tools


def test_writer_artifact_store_init_load_save(tmp_path: Path) -> None:
    async def run() -> None:
        registry = ToolRegistry()
        registry.register(WriterArtifactStoreTool)
        executor = ToolExecutor(registry)

        init_result = await executor.execute(
            WriterArtifactStoreTool.name,
            {
                "action": "init",
                "thread_id": "thread:1",
                "output_dir": str(tmp_path),
                "force_clear": True,
            },
            ToolExecutionContext(),
        )
        path = init_result.result.data.path
        assert Path(path).name == "data_thread_1.json"

        await executor.execute(
            WriterArtifactStoreTool.name,
            {"action": "save", "path": path, "payload": {"section_1": {"v1": "ok"}}},
            ToolExecutionContext(),
        )
        load_result = await executor.execute(
            WriterArtifactStoreTool.name,
            {"action": "load", "path": path},
            ToolExecutionContext(),
        )
        assert load_result.result.data.payload == {"section_1": {"v1": "ok"}}

    asyncio.run(run())


def test_writer_artifact_store_rejects_placeholder_thread_id(tmp_path: Path) -> None:
    async def run() -> None:
        registry = ToolRegistry()
        registry.register(WriterArtifactStoreTool)
        executor = ToolExecutor(registry)

        with pytest.raises(ValueError):
            await executor.execute(
                WriterArtifactStoreTool.name,
                {
                    "action": "init",
                    "thread_id": "default_user",
                    "output_dir": str(tmp_path),
                },
                ToolExecutionContext(),
            )

    asyncio.run(run())


def test_writer_artifact_store_default_dir_points_to_writer_output() -> None:
    assert default_writer_output_dir().as_posix().endswith("/report/workflows/report_generation/writer/output")


def test_dependency_context_tool_builds_batches_from_explicit_map() -> None:
    async def run() -> None:
        registry = ToolRegistry()
        registry.register(DependencyContextTool)
        executor = ToolExecutor(registry)

        result = await executor.execute(
            DependencyContextTool.name,
            {
                "action": "build_batches",
                "report_plan": [{"id": "a"}, {"id": "b"}, {"id": "c"}],
                "dependency_map": {"a": [], "b": ["a"], "c": ["a"]},
            },
            ToolExecutionContext(),
        )
        assert result.result.data.batches == [["a"], ["b", "c"]]

    asyncio.run(run())


def test_dependency_context_tool_rejects_cycles() -> None:
    async def run() -> None:
        registry = ToolRegistry()
        registry.register(DependencyContextTool)
        executor = ToolExecutor(registry)

        with pytest.raises(ValueError):
            await executor.execute(
                DependencyContextTool.name,
                {
                    "action": "build_batches",
                    "report_plan": [{"id": "a"}, {"id": "b"}],
                    "dependency_map": {"a": ["b"], "b": ["a"]},
                },
                ToolExecutionContext(),
            )

    asyncio.run(run())


def test_dependency_context_tool_formats_context() -> None:
    async def run() -> None:
        registry = ToolRegistry()
        registry.register(DependencyContextTool)
        executor = ToolExecutor(registry)

        result = await executor.execute(
            DependencyContextTool.name,
            {
                "action": "format_context",
                "generated_data": {"a": {"x": "y"}},
                "dependency_ids": ["a", "missing"],
            },
            ToolExecutionContext(),
        )

        assert "【参考数据：a】" in result.result.data.context_text
        assert '"x": "y"' in result.result.data.context_text
        assert "missing" not in result.result.data.context_text

    asyncio.run(run())


def test_image_session_read_tool_reads_context_from_session_store(tmp_path: Path) -> None:
    async def run() -> None:
        store = FileSessionStore(tmp_path)
        await store.save(
            image_session_key("thread:1"),
            {
                "var_A_1_images": [
                    {"display_title": "图A.1-1 机房门禁"},
                    {"display_title": "图A.1-2 视频监控"},
                ],
                "var_A_2_images": [],
            },
        )
        registry = ToolRegistry()
        registry.register(ImageSessionReadTool)
        executor = ToolExecutor(registry)

        result = await executor.execute(
            ImageSessionReadTool.name,
            {"thread_id": "thread:1", "picture_vars": ["var_A_1_images", "var_A_2_images"]},
            ToolExecutionContext(session_store=store),
        )

        assert result.result.data.matched_vars == ["var_A_1_images"]
        assert "图A.1-1 机房门禁" in result.result.data.context_text
        assert "图A.1-2 视频监控" in result.result.data.context_text

    asyncio.run(run())


def test_legacy_writer_picture_context_uses_session_store(tmp_path: Path) -> None:
    async def prepare() -> FileSessionStore:
        store = FileSessionStore(tmp_path)
        await store.save(
            image_session_key("thread:legacy"),
            {
                "var_A_1_images": [
                    {"display_title": "图A.1-1 机房门禁"},
                    {"display_title": "图A.1-2 视频监控"},
                ],
                "var_A_2_images": [],
            },
        )
        return store

    store = asyncio.run(prepare())
    context = writer_tools.build_pictures_context(
        "thread:legacy",
        ["var_A_1_images", "var_A_2_images"],
        session_store=store,
    )

    assert "图A.1-1 机房门禁" in context
    assert "图A.1-2 视频监控" in context


def test_image_session_default_dir_points_to_image_node_sessions() -> None:
    assert default_image_session_dir().as_posix().endswith("/report/workflows/image/nodes/sessions_data")


def test_score_summary_tool_calculates_section_7() -> None:
    async def run() -> None:
        registry = ToolRegistry()
        registry.register(ScoreSummaryTool)
        executor = ToolExecutor(registry)

        result = await executor.execute(
            ScoreSummaryTool.name,
            {
                "chapter_id": "section_7",
                "all_data": {
                    "section_5_2": {"var_5_2_table_1": {"v5": 100}},
                    "section_6": {"var_6_content_1": {"v1": 0, "v2": 1}},
                },
                "state_info": {"委托单位": "甲方", "系统名称": "系统A"},
            },
            ToolExecutionContext(),
        )

        assert result.result.data.payload == {
            "var_7_content_1": {
                "v1": "甲方",
                "v2": "系统A",
                "v3": "88.0",
                "v4": "中",
                "v5": "符合",
            }
        }

    asyncio.run(run())


def test_score_summary_tool_rejects_unknown_chapter() -> None:
    async def run() -> None:
        registry = ToolRegistry()
        registry.register(ScoreSummaryTool)
        executor = ToolExecutor(registry)

        with pytest.raises(ValueError):
            await executor.execute(
                ScoreSummaryTool.name,
                {"chapter_id": "unknown", "all_data": {}, "state_info": {}},
                ToolExecutionContext(),
            )

    asyncio.run(run())
