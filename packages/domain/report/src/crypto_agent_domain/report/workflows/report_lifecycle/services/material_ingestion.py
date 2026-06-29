from __future__ import annotations

import asyncio
import inspect
import logging
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from crypto_agent_domain.report.tools import (
    AttachmentInfoTool,
    CoreInfoChapterMapTool,
    DocumentEmbeddingTool,
    KnowledgeGraphExtractTool,
    StructuredInfoExtractTool,
    StructuredPromptSpec,
    ToolExecutionContext,
    ToolExecutor,
    build_default_tool_registry,
)
from crypto_agent_domain.report.domain.report_preprocessor import info_json

from ..lifecycle import (
    ErrorCode,
    EvidenceItem,
    EvidenceSourceType,
    FileReportLifecycleStore,
    QualityGateResult,
    ReportSession,
    ServiceResult,
    StructuredInfoSnapshot,
    compute_content_hash,
)
from ..lifecycle.types import utc_now_iso


LOGGER = logging.getLogger("crypto_agent.report.ingestion")
LOGGER.setLevel(logging.INFO)


class MaterialIngestionInput(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    messages: list[Any] = Field(default_factory=list, exclude=True)
    existing_files: list[dict[str, Any]] = Field(default_factory=list)
    current_files: list[dict[str, Any]] = Field(default_factory=list)
    attachment_parse_errors: list[str] = Field(default_factory=list)
    resolved_files: list[dict[str, Any]] = Field(default_factory=list)
    existing_vector_uris: list[str] = Field(default_factory=list)
    data_dir: str | None = None
    user_text: str = ""
    text_chunks: list[str] = Field(default_factory=list)
    prompts: list[StructuredPromptSpec | dict[str, Any]] = Field(default_factory=list)
    conflict_resolution: bool = True
    structured_max_prompts_per_call: int = Field(default=1, ge=1)
    require_structured_extraction: bool = False
    context_state: dict[str, Any] = Field(default_factory=dict)
    runtime: Any = Field(default=None, exclude=True)
    progress_callback: Any = Field(default=None, exclude=True)


class MaterialIngestionResult(BaseModel):
    file_list: list[dict[str, Any]] = Field(default_factory=list)
    current_files: list[dict[str, Any]] = Field(default_factory=list)
    file_vector_uri: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    duplicate_evidence_ids: list[str] = Field(default_factory=list)
    structured_snapshot: StructuredInfoSnapshot | None = None
    core_info: dict[str, Any] = Field(default_factory=dict)
    key_info: dict[str, Any] = Field(default_factory=dict)
    system_key_info_chapter2: dict[str, Any] = Field(default_factory=dict)
    kg_candidate_extraction: dict[str, Any] = Field(default_factory=dict)
    kg_candidate_issue_count: int = 0
    extracted_field_count: int = 0
    mapped_field_count: int = 0
    tool_issues: list[dict[str, Any]] = Field(default_factory=list)


class MaterialIngestionService:
    def __init__(
        self,
        *,
        tool_executor: ToolExecutor | None = None,
        lifecycle_store: FileReportLifecycleStore,
    ) -> None:
        self.tool_executor = tool_executor or ToolExecutor(build_default_tool_registry())
        self.lifecycle_store = lifecycle_store

    async def ingest(
        self,
        session: ReportSession,
        payload: MaterialIngestionInput,
    ) -> ServiceResult:
        context = ToolExecutionContext(
            thread_id=session.thread_id,
            user_id=session.owner_user_id,
            state=payload.context_state,
            runtime=payload.runtime,
        )
        await _notify(payload.progress_callback, "正在解析报告材料...", frontend=True)
        if payload.current_files or payload.existing_files:
            file_list = list(payload.existing_files)
            current_files = list(payload.current_files)
            attachment_parse_errors = list(payload.attachment_parse_errors)
        else:
            attachment_result = await self.tool_executor.execute(
                AttachmentInfoTool.name,
                {"messages": payload.messages, "existing_files": payload.existing_files},
                context,
            )
            attachment_payload = attachment_result.result.data
            file_list = list(attachment_payload.file_list)
            current_files = list(attachment_payload.current_files)
            attachment_parse_errors = list(attachment_payload.parse_errors)
        await _notify(payload.progress_callback, f"已解析附件信息，当前消息文件 {len(current_files)} 个。")

        vector_uris = list(payload.existing_vector_uris)
        embedded_files: list[dict[str, str]] = []
        if payload.resolved_files and payload.data_dir:
            await _notify(payload.progress_callback, f"正在向量化上传材料，共 {len(payload.resolved_files)} 个文件...")
            embedding_result = await self.tool_executor.execute(
                DocumentEmbeddingTool.name,
                {
                    "files": payload.resolved_files,
                    "existing_uris": vector_uris,
                    "data_dir": payload.data_dir,
                },
                context,
            )
            embedding_payload = embedding_result.result.data
            vector_uris = embedding_payload.file_vector_uri
            embedded_files = embedding_payload.embedded_files
            embedding_issues = [failure.model_dump(mode="json") for failure in embedding_payload.failures]
            await _notify(payload.progress_callback, f"已完成材料向量化，生成 {len(vector_uris)} 个向量索引。")
        else:
            embedding_issues = []

        await _notify(payload.progress_callback, "正在登记材料证据...")
        evidence_ids, duplicate_ids = await self._upsert_material_evidence(
            session,
            user_text=payload.user_text,
            current_files=current_files,
            resolved_files=payload.resolved_files,
            embedded_files=embedded_files,
        )
        await _notify(payload.progress_callback, f"已登记材料证据，新增 {len(evidence_ids)} 条，重复 {len(duplicate_ids)} 条。")

        structured_snapshot = None
        core_info = dict(payload.context_state.get("core_info") or {})
        key_info = _initialized_key_info(payload.context_state.get("key_info"))
        system_key_info_chapter2 = dict(payload.context_state.get("system_key_info_chapter2") or {})
        extracted_field_count = 0
        mapped_field_count = 0
        extraction_issues: list[dict[str, Any]] = []
        kg_candidate_extraction: dict[str, Any] = {}
        kg_extraction_issues: list[dict[str, Any]] = []
        kg_entity_count = 0
        kg_relationship_count = 0
        structured_task = None
        kg_task = None
        if payload.text_chunks and payload.prompts:
            await _notify(
                payload.progress_callback,
                "正在执行结构化字段抽取...",
                frontend=True,
            )
            await _notify(
                payload.progress_callback,
                f"结构化字段抽取输入：文本分块 {len(payload.text_chunks)} 个，抽取提示 {len(payload.prompts)} 组。",
            )
            structured_task = asyncio.create_task(self._run_structured_extract(payload, context))
        if payload.text_chunks:
            await _notify(payload.progress_callback, "正在抽取知识图谱候选事实...", frontend=True)
            kg_task = asyncio.create_task(
                self._run_kg_extract(
                    payload,
                    context,
                    system_name=str(_first_present(core_info.get("bSystemName"), key_info.get("系统名称"), "")),
                )
            )

        if structured_task is not None and kg_task is not None:
            structured_result, kg_result = await asyncio.gather(structured_task, kg_task)
            merged_info, extraction_issues = structured_result
            kg_candidate_extraction, kg_extraction_issues, kg_entity_count, kg_relationship_count = kg_result
        elif structured_task is not None:
            merged_info, extraction_issues = await structured_task
        else:
            merged_info = {}
        if kg_task is not None and structured_task is None:
            kg_candidate_extraction, kg_extraction_issues, kg_entity_count, kg_relationship_count = await kg_task

        if structured_task is not None:
            await _notify(payload.progress_callback, f"结构化模型返回 {len(merged_info)} 个候选字段。")
            for key, value in merged_info.items():
                normalized_key = _normalize_info_key(key)
                core_key = _strip_core_info_prefix(normalized_key)
                if not _is_present(value):
                    continue
                extracted_field_count += 1
                if normalized_key in key_info:
                    key_info[normalized_key] = value
                    mapped_field_count += 1
                elif core_key in key_info:
                    key_info[core_key] = value
                    mapped_field_count += 1
                if normalized_key.startswith("核心信息表-"):
                    core_info[core_key] = value
                    mapped_field_count += 1
                elif normalized_key in _CORE_INFO_KEYS:
                    core_info[normalized_key] = value
                    mapped_field_count += 1

            if extracted_field_count > 0:
                await _notify(payload.progress_callback, "正在映射第二章被测系统核心信息...")
                chapter_result = await self.tool_executor.execute(
                    CoreInfoChapterMapTool.name,
                    {"merged_info": merged_info},
                    context,
                )
                chapter_patch = chapter_result.result.data.chapter_patch
                for chapter_id, values in chapter_patch.items():
                    system_key_info_chapter2.setdefault(chapter_id, {})
                    system_key_info_chapter2[chapter_id].update(values)

                snapshot_hash = compute_content_hash(
                    {
                        "evidence_ids": evidence_ids,
                        "core_info": core_info,
                        "key_info": _present_values(key_info),
                        "system_key_info_chapter2": system_key_info_chapter2,
                        "merged_info": merged_info,
                    }
                )
                structured_snapshot = StructuredInfoSnapshot(
                    snapshot_id=f"structured_{snapshot_hash[:16]}",
                    evidence_ids=evidence_ids,
                    core_info=core_info,
                    key_info=_present_values(key_info),
                    system_key_info_chapter2=system_key_info_chapter2,
                    content_hash=snapshot_hash,
                )
                structured_evidence = EvidenceItem(
                    evidence_id=f"ev_structured_{snapshot_hash[:16]}",
                    source_type=EvidenceSourceType.STRUCTURED_EXTRACT,
                    source_ref=structured_snapshot.snapshot_id,
                    content_hash=snapshot_hash,
                    structured_ref=structured_snapshot.snapshot_id,
                    summary=f"structured_fields={extracted_field_count}",
                )
                structured_id, structured_duplicate = await self._upsert_evidence(session, structured_evidence)
                if structured_duplicate:
                    duplicate_ids.append(structured_id)
                else:
                    evidence_ids.append(structured_id)
                await _notify(payload.progress_callback, f"已保存结构化抽取快照，共提取 {extracted_field_count} 个字段。")

        if kg_task is not None:
            await _notify(
                payload.progress_callback,
                f"知识图谱候选事实抽取完成：实体 {kg_entity_count} 个，关系 {kg_relationship_count} 条，问题 {len(kg_extraction_issues)} 个。",
                frontend=True,
            )

        if payload.require_structured_extraction and extracted_field_count == 0:
            failure_message = _structured_extraction_failure_message(extraction_issues)
            await _notify(payload.progress_callback, failure_message, frontend=True)
            return ServiceResult(
                status="failed",
                gate_results=[
                    QualityGateResult(
                        gate="evidence",
                        passed=False,
                        message=failure_message,
                        error_code=ErrorCode.TOOL_EXECUTION_FAILED,
                        error_details={
                            "stage": "structured_extract",
                            "issue_count": len(extraction_issues),
                        },
                    )
                ],
                error_code=ErrorCode.TOOL_EXECUTION_FAILED,
                message=failure_message,
                data={
                    "tool_issues": extraction_issues,
                    "extracted_field_count": extracted_field_count,
                    "mapped_field_count": mapped_field_count,
                    "kg_candidate_extraction": kg_candidate_extraction,
                    "kg_candidate_issue_count": len(kg_extraction_issues),
                },
            )

        if not session.evidence_index:
            session.updated_at = utc_now_iso()
            await self.lifecycle_store.save_session(session, expected_sequence=session.sequence_number)

        result = MaterialIngestionResult(
            file_list=file_list,
            current_files=current_files,
            file_vector_uri=vector_uris,
            evidence_ids=evidence_ids,
            duplicate_evidence_ids=duplicate_ids,
            structured_snapshot=structured_snapshot,
            core_info=core_info,
            key_info=key_info,
            system_key_info_chapter2=system_key_info_chapter2,
            kg_candidate_extraction=kg_candidate_extraction,
            kg_candidate_issue_count=len(kg_extraction_issues),
            extracted_field_count=extracted_field_count,
            mapped_field_count=mapped_field_count,
            tool_issues=[
                *(_tool_issue("attachment", err) for err in attachment_parse_errors),
                *(_tool_issue("document_embedding", item.get("error", ""), item) for item in embedding_issues),
                *extraction_issues,
                *kg_extraction_issues,
            ],
        )
        return ServiceResult(status="succeeded", data=result.model_dump(mode="json"))

    async def _upsert_material_evidence(
        self,
        session: ReportSession,
        *,
        user_text: str,
        current_files: list[dict[str, Any]],
        resolved_files: list[dict[str, Any]],
        embedded_files: list[dict[str, str]],
    ) -> tuple[list[str], list[str]]:
        evidence_ids: list[str] = []
        duplicate_ids: list[str] = []
        embedded_by_id = {item["file_id"]: item["uri"] for item in embedded_files if "file_id" in item and "uri" in item}

        if user_text.strip():
            content_hash = compute_content_hash(user_text.strip())
            evidence = EvidenceItem(
                evidence_id=f"ev_text_{content_hash[:16]}",
                source_type=EvidenceSourceType.USER_TEXT,
                source_ref="message",
                content_hash=content_hash,
                summary=_summarize_text(user_text),
            )
            evidence_id, is_duplicate = await self._upsert_evidence(session, evidence)
            (duplicate_ids if is_duplicate else evidence_ids).append(evidence_id)

        current_file_ids = {str(item.get("id")) for item in current_files if isinstance(item, dict) and item.get("id")}
        for file_info in resolved_files:
            file_id = str(file_info.get("id") or "")
            if current_file_ids and file_id not in current_file_ids:
                continue
            material_text = _extract_file_text(file_info)
            hash_payload = material_text if material_text else file_info
            content_hash = compute_content_hash(hash_payload)
            evidence = EvidenceItem(
                evidence_id=f"ev_file_{content_hash[:16]}",
                source_type=EvidenceSourceType.UPLOADED_FILE,
                source_ref=file_id or str(file_info.get("filename") or "uploaded_file"),
                content_hash=content_hash,
                extracted_text_ref=f"file_content/{file_id}" if material_text and file_id else None,
                vector_ref=embedded_by_id.get(file_id),
                summary=_summarize_text(material_text) if material_text else "uploaded_file",
            )
            evidence_id, is_duplicate = await self._upsert_evidence(session, evidence)
            (duplicate_ids if is_duplicate else evidence_ids).append(evidence_id)

        return evidence_ids, duplicate_ids

    async def _upsert_evidence(self, session: ReportSession, evidence: EvidenceItem) -> tuple[str, bool]:
        evidence_id, is_duplicate, updated_session = await self.lifecycle_store.upsert_evidence(session, evidence)
        session.evidence_index = updated_session.evidence_index
        session.updated_at = updated_session.updated_at
        return evidence_id, is_duplicate

    @staticmethod
    def _prompt_to_dict(prompt: StructuredPromptSpec | dict[str, Any]) -> dict[str, Any]:
        if isinstance(prompt, StructuredPromptSpec):
            return prompt.model_dump(mode="json")
        return dict(prompt)

    async def _run_structured_extract(
        self,
        payload: MaterialIngestionInput,
        context: ToolExecutionContext,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        try:
            extract_result = await self.tool_executor.execute(
                StructuredInfoExtractTool.name,
                {
                    "text_chunks": payload.text_chunks,
                    "prompts": [self._prompt_to_dict(prompt) for prompt in payload.prompts],
                    "conflict_resolution": payload.conflict_resolution,
                    "max_prompts_per_call": payload.structured_max_prompts_per_call,
                },
                context,
            )
        except Exception as exc:
            LOGGER.exception("[report_ingestion] structured extraction tool failed")
            return {}, [
                _tool_issue(
                    "structured_extract",
                    f"tool_execution_failed:{exc.__class__.__name__}",
                    {"error_class": exc.__class__.__name__, "message": str(exc)[:300]},
                )
            ]
        extract_payload = extract_result.result.data
        return dict(extract_payload.merged_info), [
            _tool_issue("structured_extract", issue.message, issue.model_dump(mode="json"))
            for issue in extract_payload.issues
        ]

    async def _run_kg_extract(
        self,
        payload: MaterialIngestionInput,
        context: ToolExecutionContext,
        *,
        system_name: str,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], int, int]:
        try:
            kg_result = await self.tool_executor.execute(
                KnowledgeGraphExtractTool.name,
                {"text_chunks": payload.text_chunks, "system_name": system_name},
                context,
            )
        except Exception as exc:
            LOGGER.exception("[report_ingestion] knowledge graph extraction tool failed")
            return {}, [
                _tool_issue(
                    "knowledge_graph_extract",
                    f"tool_execution_failed:{exc.__class__.__name__}",
                    {"error_class": exc.__class__.__name__, "message": str(exc)[:300]},
                )
            ], 0, 0
        kg_payload = kg_result.result.data
        issues = [
            *(_tool_issue("knowledge_graph_extract", issue.message, issue.model_dump(mode="json")) for issue in kg_payload.issues),
            *(_tool_issue("knowledge_graph_extract", str(issue.get("message") or issue), issue) for issue in kg_payload.validation_issues),
            *(
                _tool_issue("knowledge_graph_extract", issue.message, issue.model_dump(mode="json"))
                for issue in kg_payload.extraction.issues
            ),
        ]
        return (
            kg_payload.extraction.model_dump(mode="json"),
            issues,
            len(kg_payload.extraction.entities),
            len(kg_payload.extraction.relationships),
        )


def _normalize_info_key(key: str) -> str:
    return str(key).replace(",", "，").replace("(", "（").replace(")", "）").replace(" ", "")


def _strip_core_info_prefix(key: str) -> str:
    return key.removeprefix("核心信息表-")


def _core_info_keys() -> set[str]:
    from crypto_agent_domain.report.domain.report_preprocessor import schema

    core_schema = schema.get("核心信息表", {})
    return {_normalize_info_key(str(key)) for key in core_schema} if isinstance(core_schema, dict) else set()


_CORE_INFO_KEYS = _core_info_keys()


def _initialized_key_info(existing: Any) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for fields in info_json.values():
        for field in fields:
            output.setdefault(str(field), None)
    if isinstance(existing, dict):
        for key, value in existing.items():
            output[_normalize_info_key(str(key))] = value
    return output


def _is_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str) and not value.strip():
        return False
    if isinstance(value, (list, tuple, set, dict)) and not value:
        return False
    return True


def _first_present(*values: Any) -> Any:
    for value in values:
        if _is_present(value):
            return value
    return ""


def _present_values(values: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in values.items() if _is_present(value)}


def _extract_file_text(file_info: dict[str, Any]) -> str:
    data = file_info.get("data")
    if isinstance(data, dict) and data.get("content") is not None:
        return str(data.get("content"))
    if file_info.get("content") is not None:
        return str(file_info.get("content"))
    return ""


def _summarize_text(value: str, limit: int = 160) -> str:
    normalized = " ".join(str(value).split())
    return normalized[:limit]


def _tool_issue(stage: str, message: str, details: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"stage": stage, "message": message, "details": details or {}}


def _structured_extraction_failure_message(extraction_issues: list[dict[str, Any]]) -> str:
    if not extraction_issues:
        return "结构化信息提取失败：模型未返回可用字段。"
    first_issue = extraction_issues[0]
    details = first_issue.get("details") if isinstance(first_issue, dict) else {}
    prompt_path = ""
    if isinstance(details, dict):
        prompt_path = str(details.get("prompt_path") or "").strip()
    reason = str(first_issue.get("message") or "unknown").strip()
    if prompt_path:
        return f"结构化信息提取失败：{prompt_path} 返回失败（{reason}）。"
    return f"结构化信息提取失败：{reason}。"


async def _notify(progress_callback: Any, message: str, *, frontend: bool = False) -> None:
    LOGGER.info("[report_ingestion] %s", message)
    if progress_callback is None or not frontend:
        return
    result = progress_callback(message)
    if inspect.isawaitable(result):
        await result
