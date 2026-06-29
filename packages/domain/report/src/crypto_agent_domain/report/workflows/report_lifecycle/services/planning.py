from __future__ import annotations

from collections import Counter
from typing import Any

from pydantic import BaseModel, Field

from crypto_agent_domain.report.domain.report_schema import REPORT_STRUCTURE
from crypto_agent_domain.report.domain.report_schema import CHAPTER_SCHEMAS, ChapterSchema

from ..lifecycle import ErrorCode, QualityGateResult, ServiceResult


class ReportChapterPlanItem(BaseModel):
    id: str
    title: str
    prompts: list[str] = Field(default_factory=list)
    key_info_filter: list[str] | None = None
    dep_chapters: list[str] = Field(default_factory=list)
    dep_pictures: list[str] = Field(default_factory=list)


class ReportPlanningInput(BaseModel):
    chapter_ids: list[str] | None = None


class ReportPlanningResult(BaseModel):
    report_plan: list[dict[str, str]]
    chapter_specs: dict[str, ReportChapterPlanItem]
    dependency_map: dict[str, list[str]]
    picture_dependency_map: dict[str, list[str]]
    prompt_map: dict[str, list[str]]


class ReportPlanningService:
    def load_plan(self, payload: ReportPlanningInput | None = None) -> ServiceResult:
        request = payload or ReportPlanningInput()
        selected_ids = set(request.chapter_ids or [])
        raw_plan: list[dict[str, str]] = []
        structure_gates: list[QualityGateResult] = []
        for index, item in enumerate(REPORT_STRUCTURE):
            if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not isinstance(item.get("title"), str):
                structure_gates.append(
                    QualityGateResult(
                        gate="plan",
                        passed=False,
                        message="report structure item must contain string id and title",
                        error_code=ErrorCode.SCHEMA_MISMATCH,
                        error_details={"resource_ref": f"REPORT_STRUCTURE[{index}]"},
                    )
                )
                continue
            if selected_ids and item["id"] not in selected_ids:
                continue
            raw_plan.append({"id": item["id"], "title": item["title"]})

        gate_results = [*structure_gates, *self._validate_plan(raw_plan, selected_ids)]
        if any(not gate.passed for gate in gate_results):
            return ServiceResult(
                status="failed",
                gate_results=gate_results,
                error_code=ErrorCode.SCHEMA_MISMATCH,
                message="report plan schema validation failed",
            )

        chapter_specs: dict[str, ReportChapterPlanItem] = {}
        dependency_map: dict[str, list[str]] = {}
        picture_dependency_map: dict[str, list[str]] = {}
        prompt_map: dict[str, list[str]] = {}
        for item in raw_plan:
            schema = require_chapter_schema(item["id"])
            spec = ReportChapterPlanItem(
                id=item["id"],
                title=item["title"],
                prompts=list(schema.prompts),
                key_info_filter=list(schema.key_info_filter) if schema.key_info_filter is not None else None,
                dep_chapters=list(schema.dep_chapters),
                dep_pictures=list(schema.dep_pictures or []),
            )
            chapter_specs[item["id"]] = spec
            dependency_map[item["id"]] = list(spec.dep_chapters)
            picture_dependency_map[item["id"]] = list(spec.dep_pictures)
            prompt_map[item["id"]] = list(spec.prompts)

        result = ReportPlanningResult(
            report_plan=raw_plan,
            chapter_specs=chapter_specs,
            dependency_map=dependency_map,
            picture_dependency_map=picture_dependency_map,
            prompt_map=prompt_map,
        )
        return ServiceResult(
            status="succeeded",
            gate_results=gate_results,
            data=result.model_dump(mode="json"),
        )

    def _validate_plan(
        self,
        raw_plan: list[dict[str, str]],
        selected_ids: set[str],
    ) -> list[QualityGateResult]:
        gates: list[QualityGateResult] = []

        plan_ids = [item["id"] for item in raw_plan]
        unknown_selected = sorted(selected_ids.difference({str(item["id"]) for item in REPORT_STRUCTURE}))
        if unknown_selected:
            gates.append(
                QualityGateResult(
                    gate="plan",
                    passed=False,
                    message="selected chapter id is not present in report structure",
                    error_code=ErrorCode.SECTION_NOT_FOUND,
                    error_details={"section_id": ",".join(unknown_selected)},
                )
            )
        if not raw_plan:
            gates.append(
                QualityGateResult(
                    gate="plan",
                    passed=False,
                    message="report plan is empty",
                    error_code=ErrorCode.SCHEMA_MISMATCH,
                )
            )
            return gates

        duplicate_ids = sorted(chapter_id for chapter_id, count in Counter(plan_ids).items() if count > 1)
        if duplicate_ids:
            gates.append(
                QualityGateResult(
                    gate="plan",
                    passed=False,
                    message="report plan contains duplicate chapter ids",
                    error_code=ErrorCode.SCHEMA_MISMATCH,
                    error_details={"chapter_id": ",".join(duplicate_ids)},
                )
            )

        plan_id_set = set(plan_ids)
        for item in raw_plan:
            chapter_id = item["id"]
            schema = CHAPTER_SCHEMAS.get(chapter_id)
            if not isinstance(schema, ChapterSchema):
                gates.append(
                    QualityGateResult(
                        gate="plan",
                        passed=False,
                        message="chapter schema is missing",
                        error_code=ErrorCode.SECTION_SCHEMA_INVALID,
                        error_details={"section_id": chapter_id},
                    )
                )
                continue
            missing_deps = sorted(set(schema.dep_chapters or []).difference(plan_id_set))
            if missing_deps:
                gates.append(
                    QualityGateResult(
                        gate="plan",
                        passed=False,
                        message="chapter dependency is not present in report plan",
                        error_code=ErrorCode.SECTION_SCHEMA_INVALID,
                        error_details={"section_id": chapter_id, "resource_ref": ",".join(missing_deps)},
                    )
                )

        if not gates:
            gates.append(QualityGateResult(gate="plan", passed=True, message="report plan schema is valid"))
        return gates


def require_chapter_schema(chapter_id: str) -> ChapterSchema:
    schema = CHAPTER_SCHEMAS.get(chapter_id)
    if not isinstance(schema, ChapterSchema):
        raise ValueError(f"chapter schema is missing: {chapter_id}")
    return schema


def slice_chapter_key_info(state: dict[str, Any], chapter_id: str) -> dict[str, Any]:
    schema = require_chapter_schema(chapter_id)
    key_info = state.get("key_info", {})
    if isinstance(key_info, dict):
        if schema.key_info_filter is None:
            sliced = {str(key): value for key, value in key_info.items()}
        else:
            sliced = {field: key_info.get(field, "") for field in schema.key_info_filter}
    else:
        sliced = {}

    key_info_chapter = state.get("key_info_chapter", {})
    chapter_info = key_info_chapter.get(chapter_id, {}) if isinstance(key_info_chapter, dict) else {}
    if isinstance(chapter_info, dict):
        sliced.update(chapter_info)
    if chapter_id == "system_info_table":
        core_info = state.get("core_info", {})
        if isinstance(core_info, dict):
            sliced = {**core_info, **sliced}
    if chapter_id.startswith("section_2_"):
        chapter2_info = state.get("system_key_info_chapter2", {})
        extra = chapter2_info.get(chapter_id, {}) if isinstance(chapter2_info, dict) else {}
        if isinstance(extra, dict):
            sliced.update(extra)
    return sliced
