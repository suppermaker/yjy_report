from __future__ import annotations

import os
from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig

from crypto_agent_domain.report.domain.report_preprocessor import schema as structured_info_schema
from crypto_agent_domain.report.domain.report_preprocessor import generate_prompts, split_text_to_chunks
from crypto_agent_domain.report.domain.report_prompt_loader import load_prompt

from ..context import ReportState
from ..lifecycle import ErrorCode, FileReportLifecycleStore, IntentKind, QualityGateResult, ReportSession, ServiceResult
from ..runtime_config import _build_lifecycle_store, _configurable, _lifecycle_runtime_config
from ..services import (
    DataCollectionInput,
    DataCollectionService,
    MaterialIngestionInput,
    MaterialIngestionService,
    UploadedFileResolutionInput,
    UploadedFileResolutionService,
    collect_report_material_sources,
    normalized_file_descriptors_from_sources,
    resolved_files_from_sources,
)
from ..services.knowledge_graph import KnowledgeGraphIngestInput, KnowledgeGraphService
from .base import _emit_content, _fold_process_logs, _intent_from_state, _last_user_text, _session_from_state

STRUCTURED_INFO_CHUNK_SIZE = 20_000

def _message_text_chunks(user_text: str, state: ReportState | dict[str, Any], cfg: dict[str, Any]) -> list[str]:
    explicit_chunks = state.get("text_chunks") or cfg.get("text_chunks")
    if explicit_chunks:
        return list(explicit_chunks)
    text_parts = [_extract_resolved_file_text(file_info) for file_info in state.get("resolved_files") or cfg.get("resolved_files") or []]
    if user_text.strip():
        text_parts.append(user_text)
    combined_text = "\n\n".join(part for part in text_parts if part.strip())
    if not combined_text.strip():
        return []
    return split_text_to_chunks(combined_text, STRUCTURED_INFO_CHUNK_SIZE)


def _extract_resolved_file_text(file_info: Any) -> str:
    if not isinstance(file_info, dict):
        return ""
    data = file_info.get("data")
    if isinstance(data, dict) and data.get("content") is not None:
        return str(data.get("content"))
    if file_info.get("content") is not None:
        return str(file_info.get("content"))
    return ""


def _structured_prompts(state: ReportState | dict[str, Any], cfg: dict[str, Any]) -> list[Any]:
    if cfg.get("structured_extract_enabled") is False:
        return []
    explicit_prompts = state.get("structured_prompts") or cfg.get("structured_prompts")
    if explicit_prompts:
        return [_normalize_structured_prompt(prompt, index) for index, prompt in enumerate(explicit_prompts)]
    target_depth = int(cfg.get("structured_prompt_depth") or state.get("structured_prompt_depth") or 3)
    prompts = generate_prompts(
        structured_info_schema,
        target_depth=target_depth,
        prompt_template=load_prompt("parse_user_info_prompt"),
    )
    return [_normalize_structured_prompt(prompt, index) for index, prompt in enumerate(prompts)]


def _normalize_structured_prompt(prompt: Any, index: int) -> dict[str, Any]:
    item = dict(prompt)
    if not str(item.get("path") or "").strip():
        item["path"] = f"root_{index}"
    return item


def _data_collection_input(state: ReportState | dict[str, Any], cfg: dict[str, Any]) -> DataCollectionInput:
    online_edit_base_api = (
        cfg["online_edit_base_api"] if "online_edit_base_api" in cfg else os.environ.get("ONLINE_EDIT_BASE_API")
    )
    user_jump_url = cfg["user_jump_url"] if "user_jump_url" in cfg else os.environ.get("USER_JUMP_URL")
    return DataCollectionInput(
        key_info=dict(state.get("key_info") or cfg.get("key_info") or {}),
        core_info=dict(state.get("core_info") or cfg.get("core_info") or {}),
        system_key_info_chapter2=dict(
            state.get("system_key_info_chapter2") or cfg.get("system_key_info_chapter2") or {}
        ),
        key_info_chapter=dict(state.get("key_info_chapter") or cfg.get("key_info_chapter") or {}),
        online_edit_base_api=online_edit_base_api,
        user_jump_url=user_jump_url,
        project_id=str(cfg.get("project_id") or "3"),
        file_id=str(cfg.get("file_id") or "1"),
        version_id=str(cfg.get("version_id") or "1"),
    )


def _collection_snapshot_from_data(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "collection_source": data.get("collection_source") or "session_snapshot",
        "key_info_chapter": dict(data.get("key_info_chapter") or {}),
        "key_info": dict(data.get("key_info") or {}),
        "core_info": dict(data.get("core_info") or {}),
        "system_key_info_chapter2": dict(data.get("system_key_info_chapter2") or {}),
        "collection_url": data.get("collection_url"),
    }


async def _persist_collection_snapshot(
    store: FileReportLifecycleStore,
    session: ReportSession,
    data: dict[str, Any],
) -> ReportSession:
    current_session = await store.load_session(session.thread_id, session.owner_user_id)
    current_session.collection_snapshot = _collection_snapshot_from_data(data)
    await store.save_session(current_session, expected_sequence=current_session.sequence_number)
    return current_session


async def _ingest_collection_to_knowledge_graph(
    session: ReportSession,
    data: dict[str, Any],
    state: ReportState | dict[str, Any],
    config: RunnableConfig,
) -> dict[str, Any]:
    service = KnowledgeGraphService()
    if not service.is_enabled():
        await _emit_content("Neo4j 知识图谱未启用，跳过入图。\n", config)
        return {"kg_status": "disabled"}
    await _emit_content("正在写入 Neo4j 知识图谱...\n", config)
    material_result = dict(state.get("material_ingestion_result") or {})
    result = service.ingest_report_materials(
        session,
        KnowledgeGraphIngestInput(
            key_info=dict(data.get("key_info") or {}),
            core_info=dict(data.get("core_info") or {}),
            system_key_info_chapter2=dict(data.get("system_key_info_chapter2") or {}),
            evidence_ids=list(material_result.get("evidence_ids") or []),
            report_id=state.get("report_id"),
            project_id=state.get("project_id"),
            candidate_extraction=material_result.get("kg_candidate_extraction") or None,
        ),
    )
    if result.status != "succeeded":
        message = "Neo4j 知识图谱写入失败，请检查 REPORT_KG_* 配置和 Neo4j 服务状态。"
        await _emit_content(message, config)
        return {"kg_status": "failed", "service_result": result, "message": message}
    kg_data = dict(result.data)
    await _emit_content(
        "Neo4j 知识图谱写入完成："
        f"workspace_id={kg_data.get('workspace_id') or session.thread_id}，"
        f"节点 {kg_data.get('node_count', 0)} 个，关系 {kg_data.get('relationship_count', 0)} 条。\n",
        config,
    )
    return kg_data


async def _ensure_collection_in_knowledge_graph(
    session: ReportSession,
    data: dict[str, Any],
    state: ReportState | dict[str, Any],
    config: RunnableConfig,
) -> dict[str, Any]:
    existing = dict(state.get("knowledge_graph_result") or {})
    if existing.get("kg_status") == "ingested":
        return existing
    return await _ingest_collection_to_knowledge_graph(session, data, state, config)


async def ingest_materials_node(state: ReportState, config: RunnableConfig) -> dict[str, Any]:
    runtime_config = _lifecycle_runtime_config(state, config)
    session = _session_from_state(state)
    store = _build_lifecycle_store(runtime_config)
    cfg = _configurable(runtime_config)
    user_text = str(state.get("user_text") or cfg.get("user_text") or _last_user_text(state.get("messages")) or "")
    material_sources = collect_report_material_sources(dict(state))
    source_file_descriptors = normalized_file_descriptors_from_sources(material_sources)
    source_resolved_files = resolved_files_from_sources(material_sources)
    explicit_file_list = source_file_descriptors or list(state.get("file_list") or cfg.get("file_list") or [])
    explicit_current_files = source_file_descriptors or list(state.get("current_files") or cfg.get("current_files") or [])
    explicit_resolved_files = source_resolved_files or list(state.get("resolved_files") or cfg.get("resolved_files") or [])
    file_resolution = await UploadedFileResolutionService().resolve(
        UploadedFileResolutionInput(
            messages=list(state.get("messages") or []),
            file_list=explicit_file_list,
            current_files=explicit_current_files,
            existing_files=explicit_file_list or list(state.get("file_list") or cfg.get("existing_files") or cfg.get("file_list") or []),
            existing_resolved_files=explicit_resolved_files,
            openwebui_base_api=cfg.get("openwebui_base_api") or os.environ.get("OPENWEBUI_BASE_API"),
            agent_secret=cfg.get("crypto_agent_secret") or os.environ.get("CRYPTO_AGENT_SECRET"),
            http_client=cfg.get("report_http_client"),
        )
    )
    runtime_state = {
        **state,
        "file_list": file_resolution.file_list,
        "current_files": file_resolution.current_files,
        "resolved_files": file_resolution.resolved_files,
    }
    text_chunks = _message_text_chunks(user_text, runtime_state, cfg)
    prompts = _structured_prompts(state, cfg) if text_chunks else []
    require_structured_extraction = _intent_from_state(state).intent == IntentKind.MANAGE_MATERIALS
    if require_structured_extraction and file_resolution.current_files and not any(
        _extract_resolved_file_text(file_info).strip() for file_info in file_resolution.resolved_files
    ):
        message = "附件正文读取失败，无法进行结构化信息提取。请确认上传文件已完成文本解析，且文件接口返回 data.content。"
        await _emit_content(message, config)
        return {
            "service_result": ServiceResult(
                status="failed",
                gate_results=[
                    QualityGateResult(
                        gate="evidence",
                        passed=False,
                        message="uploaded file content is empty",
                        error_code=ErrorCode.TOOL_EXECUTION_FAILED,
                        error_details={"stage": "file_resolution"},
                    )
                ],
                error_code=ErrorCode.TOOL_EXECUTION_FAILED,
                message="uploaded file content is empty",
                data={"tool_issues": file_resolution.issues},
            ),
            "lifecycle_status": "failed",
            "messages": [AIMessage(content=message)],
        }
    if require_structured_extraction and not text_chunks:
        message = "结构化信息提取未启动，未进入数据收集系统：没有收到可用于提取的材料正文。"
        await _emit_content(message, config)
        return {
            "service_result": ServiceResult(
                status="failed",
                gate_results=[
                    QualityGateResult(
                        gate="evidence",
                        passed=False,
                        message="structured extraction input is empty",
                        error_code=ErrorCode.TOOL_EXECUTION_FAILED,
                        error_details={"stage": "structured_extract"},
                    )
                ],
                error_code=ErrorCode.TOOL_EXECUTION_FAILED,
                message="structured extraction input is empty",
            ),
            "lifecycle_status": "failed",
            "messages": [AIMessage(content=message)],
        }
    if require_structured_extraction and not prompts:
        message = "结构化信息提取未启动，未进入数据收集系统：结构化抽取提示未启用。"
        await _emit_content(message, config)
        return {
            "service_result": ServiceResult(
                status="failed",
                gate_results=[
                    QualityGateResult(
                        gate="evidence",
                        passed=False,
                        message="structured extraction prompts are disabled",
                        error_code=ErrorCode.TOOL_EXECUTION_FAILED,
                        error_details={"stage": "structured_extract"},
                    )
                ],
                error_code=ErrorCode.TOOL_EXECUTION_FAILED,
                message="structured extraction prompts are disabled",
            ),
            "lifecycle_status": "failed",
            "messages": [AIMessage(content=message)],
        }
    async def progress(message: str) -> None:
        await _emit_content(f"{message}\n", config)

    payload = MaterialIngestionInput(
        messages=list(state.get("messages") or []),
        existing_files=file_resolution.file_list,
        current_files=file_resolution.current_files,
        attachment_parse_errors=[str(issue.get("message") or issue) for issue in file_resolution.issues],
        resolved_files=file_resolution.resolved_files,
        existing_vector_uris=list(state.get("file_vector_uri") or cfg.get("existing_vector_uris") or []),
        data_dir=cfg.get("data_dir") or state.get("data_dir"),
        user_text=user_text,
        text_chunks=text_chunks,
        prompts=prompts,
        conflict_resolution=bool(cfg.get("conflict_resolution", state.get("conflict_resolution", True))),
        structured_max_prompts_per_call=int(cfg.get("structured_max_prompts_per_call") or 1),
        require_structured_extraction=require_structured_extraction,
        context_state=dict(runtime_state),
        progress_callback=progress,
    )
    async with _fold_process_logs(config):
        if text_chunks and prompts:
            await _emit_content("正在提取并合并结构化信息...\n", config)
        result = await MaterialIngestionService(lifecycle_store=store).ingest(session, payload)
    if result.status != "succeeded":
        reason = str(result.message or "").strip()
        if reason:
            if "结构化信息提取失败" in reason:
                message = reason
            else:
                message = f"结构化信息提取失败，未进入数据收集系统：{reason}"
        else:
            message = "结构化信息提取失败，未进入数据收集系统。请检查输入材料或抽取模型输出。"
        await _emit_content(message, config)
        return {
            "service_result": result,
            "lifecycle_status": "failed",
            "messages": [AIMessage(content=message)],
        }
    data = dict(result.data)
    early_kg_result = await _ensure_collection_in_knowledge_graph(
        session,
        {
            "key_info": data.get("key_info", {}),
            "core_info": data.get("core_info", {}),
            "system_key_info_chapter2": data.get("system_key_info_chapter2", {}),
        },
        {**state, "material_ingestion_result": data},
        config,
    )
    if early_kg_result.get("kg_status") == "failed":
        return {
            "service_result": early_kg_result.get("service_result"),
            "lifecycle_status": "failed",
            "messages": [AIMessage(content=str(early_kg_result.get("message") or ""))],
        }
    updates = {
        "service_result": result,
        "material_ingestion_result": data,
        "file_list": data.get("file_list", []),
        "current_files": data.get("current_files", []),
        "file_vector_uri": data.get("file_vector_uri", []),
        "key_info": data.get("key_info", {}),
        "core_info": data.get("core_info", {}),
        "system_key_info_chapter2": data.get("system_key_info_chapter2", {}),
        "knowledge_graph_result": early_kg_result,
    }
    return updates


async def sync_collected_info_node(state: ReportState, config: RunnableConfig) -> dict[str, Any]:
    session = _session_from_state(state)
    runtime_config = _lifecycle_runtime_config(state, config)
    cfg = _configurable(runtime_config)
    store = _build_lifecycle_store(runtime_config)
    collection_input = _data_collection_input(state, cfg)
    result = await DataCollectionService().save_extracted(session, collection_input)
    if result.status != "succeeded":
        local_input = collection_input.model_copy(update={"online_edit_base_api": None, "user_jump_url": None})
        local_result = await DataCollectionService().save_extracted(session, local_input)
        if local_result.status != "succeeded":
            message = "报告材料已提取，但同步数据收集系统失败，请检查在线数据收集系统配置。"
            await _emit_content(message, config)
            return {"service_result": result, "lifecycle_status": "failed", "messages": [AIMessage(content=message)]}
        data = dict(local_result.data)
        persisted_session = await _persist_collection_snapshot(store, session, data)
        kg_result = await _ensure_collection_in_knowledge_graph(persisted_session, data, state, config)
        if kg_result.get("kg_status") == "failed":
            return {
                "service_result": kg_result.get("service_result"),
                "lifecycle_status": "failed",
                "messages": [AIMessage(content=str(kg_result.get("message") or ""))],
            }
        extraction_count = int((state.get("material_ingestion_result") or {}).get("extracted_field_count") or 0)
        message = (
            f"已完成结构化信息提取，共提取 {extraction_count} 个字段。"
            "在线数据收集系统同步失败，已保留本次提取结果，可直接回复“确认生成密测报告正文”继续生成。"
        )
        await _emit_content(message, config)
        service_result = local_result.model_copy(
            update={
                "message": "data collection kept in session after online sync failed",
                "data": {
                    **data,
                    "online_sync_status": "failed",
                    "online_sync_error_code": str(result.error_code or ""),
                },
            }
        )
        return {
            "service_result": service_result,
            "report_session": persisted_session,
            "key_info_chapter": data.get("key_info_chapter", {}),
            "key_info": data.get("key_info", {}),
            "core_info": data.get("core_info", {}),
            "system_key_info_chapter2": data.get("system_key_info_chapter2", {}),
            "collection_url": None,
            "knowledge_graph_result": kg_result,
            "final_message": message,
            "messages": [AIMessage(content=message)],
            "lifecycle_status": "passed",
            "report_generated": False,
        }
    data = dict(result.data)
    persisted_session = await _persist_collection_snapshot(store, session, data)
    kg_result = await _ensure_collection_in_knowledge_graph(persisted_session, data, state, config)
    if kg_result.get("kg_status") == "failed":
        return {
            "service_result": kg_result.get("service_result"),
            "lifecycle_status": "failed",
            "messages": [AIMessage(content=str(kg_result.get("message") or ""))],
        }
    collection_url = data.get("collection_url")
    if collection_url:
        extraction_count = int((state.get("material_ingestion_result") or {}).get("extracted_field_count") or 0)
        message = (
            f"已完成结构化信息提取，共提取 {extraction_count} 个字段，并已写入数据收集系统。\n"
            f"🔗 请[点击此处]({collection_url})查看和补充系统信息。\n"
            "✅ 信息确认无误后，回复“确认生成密测报告正文”。"
        )
    else:
        extraction_count = int((state.get("material_ingestion_result") or {}).get("extracted_field_count") or 0)
        message = (
            f"已完成结构化信息提取，共提取 {extraction_count} 个字段。"
            "被测系统信息已经准备好为您生成报告。信息确认无误后，回复“确认生成密测报告正文”。"
        )
    await _emit_content(message, config)
    return {
        "service_result": result,
        "report_session": persisted_session,
        "key_info_chapter": data.get("key_info_chapter", {}),
        "key_info": data.get("key_info", {}),
        "core_info": data.get("core_info", {}),
        "system_key_info_chapter2": data.get("system_key_info_chapter2", {}),
        "collection_url": collection_url,
        "knowledge_graph_result": kg_result,
        "final_message": message,
        "messages": [AIMessage(content=message)],
        "lifecycle_status": "passed",
        "report_generated": False,
    }
