from __future__ import annotations

import json
from collections.abc import Iterable
from typing import Any

from .candidate import KnowledgeGraphCandidateExtraction, parse_candidate_extraction
from .schema import (
    ASSET_RELATIONSHIPS,
    KnowledgeGraphIngestPlan,
    KnowledgeGraphNode,
    KnowledgeGraphRelationship,
    is_empty_value,
    stable_instance_id,
)


CORE_SYSTEM_FIELD_MAP: dict[str, str] = {
    "bSystemName": "name",
    "bServiceScope": "service_scope",
    "bServiceField": "business_domain",
    "bNetType": "network_type",
    "bNetCoverage": "network_coverage",
    "bServiceObject": "service_object",
    "bIsRunning": "is_running",
    "bRunningStartTime": "running_start_time",
    "bSystemLevel": "security_level",
    "bLevelGrade": "classified_level",
}

KEY_INFO_SYSTEM_FIELD_MAP: dict[str, str] = {
    "系统名称": "name",
    "部署环境": "deployment_env",
    "主要功能": "description",
    "网络结构": "network_architecture",
    "服务器部署": "server_deployment",
    "安全区域": "security_area",
}

ASSET_FIELD_MAPPINGS: dict[str, dict[str, Any]] = {
    "dSystemAssetPhysicalEnvironment": {
        "label": "PhysicalEnvironment",
        "relationship": "HAS_PHYSICAL_ENVIRONMENT",
        "fields": {"location": "location", "status": "importance_level", "note": "remark", "order": "sort_order"},
    },
    "dSystemAssetSecurityFacilities": {
        "label": "PhysicalSecurityFacility",
        "relationship": "HAS_SECURITY_FACILITY",
        "fields": {
            "model": "model",
            "environment": "environment",
            "note": "remark",
            "order": "sort_order",
            "importance": "importance_level",
            "securityRequirements": "security_requirements",
            "isEvaluation": "is_evaluation",
        },
    },
    "dSystemAssetPasswordProducts": {
        "label": "CryptoProduct",
        "relationship": "HAS_CRYPTO_PRODUCT",
        "fields": {
            "manufacturer": "vendor",
            "model": "model",
            "certificateNumber": "certificate_no",
            "algorithm": "algorithm_names",
            "quantity": "quantity",
            "purpose": "purpose",
            "note": "remark",
            "order": "sort_order",
            "isEvaluation": "is_evaluation",
        },
    },
    "dSystemAssetServers": {
        "label": "Server",
        "relationship": "HAS_SERVER",
        "fields": {
            "manufacturer": "vendor",
            "model": "model",
            "osVersion": "os_version",
            "isVirtual": "is_virtual",
            "purpose": "purpose",
            "quantity": "quantity",
            "note": "remark",
            "order": "sort_order",
            "importance": "importance_level",
            "isEvaluation": "is_evaluation",
        },
    },
    "dSystemAssetNetworkSecurityDevices": {
        "label": "NetworkDevice",
        "relationship": "HAS_NETWORK_DEVICE",
        "fields": {
            "manufacturer": "vendor",
            "model": "model",
            "purpose": "purpose",
            "quantity": "quantity",
            "note": "remark",
            "order": "sort_order",
            "importance": "importance_level",
            "isEvaluation": "is_evaluation",
        },
    },
    "dSystemAssetDatabaseManagementSystem": {
        "label": "DatabaseSystem",
        "relationship": "USES_DATABASE",
        "fields": {
            "version": "version",
            "location": "deploy_location",
            "function": "main_function",
            "note": "remark",
            "order": "sort_order",
            "importance": "importance_level",
            "isEvaluation": "is_evaluation",
        },
    },
    "dSystemAssetCriticalBusinessApplications": {
        "label": "BusinessApplication",
        "relationship": "HAS_APPLICATION",
        "fields": {
            "version": "version",
            "location": "deploy_location",
            "function": "main_function",
            "note": "remark",
            "order": "sort_order",
        },
    },
    "dSystemAssetSystemImportantData": {
        "label": "ImportantData",
        "relationship": "HAS_IMPORTANT_DATA",
        "fields": {
            "application": "business_application_name",
            "storageLocation": "storage_location",
            "description": "description",
            "note": "remark",
            "order": "sort_order",
            "isEvaluation": "is_evaluation",
            "securityRequirements": "security_needs",
        },
    },
    "dSystemAssetSecurityManagementDocuments": {
        "label": "ManagementDocument",
        "relationship": "HAS_DOCUMENT",
        "fields": {"content": "main_content", "order": "sort_order"},
    },
    "dSystemAssetPersonnelManagement": {
        "label": "Person",
        "relationship": "HAS_PERSON",
        "fields": {"role": "role", "responsibility": "responsibility", "contact": "contact", "order": "sort_order"},
    },
    "eSystemAssetPasswordServiceProvider": {
        "label": "CryptoService",
        "relationship": "USES_CRYPTO_SERVICE",
        "fields": {"provider": "provider", "service_type": "service_type", "order": "sort_order"},
    },
}


def build_ingest_plan_from_report_data(
    *,
    workspace_id: str,
    thread_id: str,
    owner_user_id: str,
    key_info: dict[str, Any],
    core_info: dict[str, Any],
    system_key_info_chapter2: dict[str, Any],
    evidence_ids: list[str] | None = None,
    report_id: str | None = None,
    project_id: str | None = None,
    candidate_extraction: KnowledgeGraphCandidateExtraction | dict[str, Any] | None = None,
) -> KnowledgeGraphIngestPlan:
    nodes: dict[str, KnowledgeGraphNode] = {}
    relationships: dict[tuple[str, str, str], KnowledgeGraphRelationship] = {}
    issues: list[dict[str, Any]] = []

    common = {
        "workspace_id": workspace_id,
        "thread_id": thread_id,
        "owner_user_id": owner_user_id,
        "report_id": report_id,
        "project_id": project_id,
        "confidence": 1.0,
    }
    system_name = _first_present(
        core_info.get("bSystemName"),
        key_info.get("系统名称"),
        core_info.get("系统名称"),
        "未命名被测系统",
    )
    system_id = stable_instance_id(workspace_id, "System", system_name)
    report_node_id = report_id or stable_instance_id(workspace_id, "Report", f"{system_name}:report")

    report_node = KnowledgeGraphNode(
        id=report_node_id,
        labels=["Entity", "Report"],
        primary_label="Report",
        properties=_clean_properties(
            {
                **common,
                "id": report_node_id,
                "name": f"{system_name}密评报告",
                "system_id": system_id,
            }
        ),
    )
    nodes[report_node.id] = report_node

    system_properties: dict[str, Any] = {**common, "id": system_id, "name": system_name, "report_id": report_node_id}
    for source, field_map in ((core_info, CORE_SYSTEM_FIELD_MAP), (key_info, KEY_INFO_SYSTEM_FIELD_MAP)):
        for source_key, target_key in field_map.items():
            if not is_empty_value(source.get(source_key)):
                system_properties[target_key] = source[source_key]
    system_node = KnowledgeGraphNode(
        id=system_id,
        labels=["Entity", "System"],
        primary_label="System",
        properties=_clean_properties(system_properties),
    )
    nodes[system_node.id] = system_node
    _add_relationship(relationships, report_node.id, "EVALUATES", system_node.id, common)

    for asset_field, spec in ASSET_FIELD_MAPPINGS.items():
        items = _asset_items(system_key_info_chapter2.get(asset_field))
        for index, item in enumerate(items, start=1):
            name = _first_present(item.get("name"), item.get("title"), item.get("名称"))
            if is_empty_value(name):
                issues.append({"type": "missing_entity_name", "field": asset_field, "index": index})
                continue
            label = str(spec["label"])
            node_id = stable_instance_id(workspace_id, label, name)
            properties = {
                **common,
                "id": node_id,
                "name": name,
                "system_id": system_id,
                "source_field": asset_field,
                "source_text": json.dumps(item, ensure_ascii=False),
            }
            for source_key, target_key in dict(spec["fields"]).items():
                if not is_empty_value(item.get(source_key)):
                    properties[str(target_key)] = item[source_key]
            node = KnowledgeGraphNode(
                id=node_id,
                labels=["Entity", label],
                primary_label=label,
                properties=_clean_properties(properties),
            )
            nodes[node.id] = node
            _add_relationship(relationships, system_id, str(spec["relationship"]), node.id, common | {"source_field": asset_field})

    _merge_candidate_extraction(
        nodes,
        relationships,
        issues,
        candidate_extraction,
        common=common,
        system_id=system_id,
        workspace_id=workspace_id,
    )

    for evidence_id in evidence_ids or []:
        if is_empty_value(evidence_id):
            continue
        source_ref = str(evidence_id)
        evidence_node_id = stable_instance_id(workspace_id, "Evidence", source_ref)
        evidence_node = KnowledgeGraphNode(
            id=evidence_node_id,
            labels=["Entity", "Evidence"],
            primary_label="Evidence",
            properties=_clean_properties(
                {
                    **common,
                    "id": evidence_node_id,
                    "name": source_ref,
                    "source_ref": source_ref,
                    "source_type": "report_lifecycle_evidence",
                }
            ),
        )
        nodes[evidence_node.id] = evidence_node
        _add_relationship(relationships, report_node.id, "HAS_EVIDENCE", evidence_node.id, common)

    return KnowledgeGraphIngestPlan(
        workspace_id=workspace_id,
        nodes=list(nodes.values()),
        relationships=list(relationships.values()),
        issues=issues,
    )



def _merge_candidate_extraction(
    nodes: dict[str, KnowledgeGraphNode],
    relationships: dict[tuple[str, str, str], KnowledgeGraphRelationship],
    issues: list[dict[str, Any]],
    candidate_extraction: KnowledgeGraphCandidateExtraction | dict[str, Any] | None,
    *,
    common: dict[str, Any],
    system_id: str,
    workspace_id: str,
) -> None:
    if candidate_extraction is None:
        return
    if isinstance(candidate_extraction, KnowledgeGraphCandidateExtraction):
        extraction = candidate_extraction
        validation_issues: list[dict[str, Any]] = []
    else:
        extraction, validation_issues = parse_candidate_extraction(candidate_extraction)
    issues.extend(validation_issues)
    ref_to_node_id = {"system": system_id}
    for issue in extraction.issues:
        issues.append({"type": issue.type, "message": issue.message, "source_text": issue.source_text})
    for candidate in extraction.entities:
        node_id = stable_instance_id(workspace_id, candidate.label, candidate.name)
        ref_to_node_id[candidate.ref] = node_id
        properties = {
            **common,
            "id": node_id,
            "name": candidate.name,
            "system_id": system_id,
            "source_text": candidate.source_text,
            "confidence": candidate.confidence,
            **dict(candidate.properties),
        }
        nodes[node_id] = KnowledgeGraphNode(
            id=node_id,
            labels=["Entity", candidate.label],
            primary_label=candidate.label,
            properties=_clean_properties(properties),
        )
    for index, candidate in enumerate(extraction.relationships):
        start_id = ref_to_node_id.get(candidate.start_ref)
        end_id = ref_to_node_id.get(candidate.end_ref)
        if not start_id or not end_id:
            issues.append(
                {
                    "type": "candidate_relationship_unknown_endpoint",
                    "index": index,
                    "start_ref": candidate.start_ref,
                    "end_ref": candidate.end_ref,
                    "rel_type": candidate.rel_type,
                }
            )
            continue
        _add_relationship(
            relationships,
            start_id,
            candidate.rel_type,
            end_id,
            {
                **common,
                "source_text": candidate.source_text,
                "confidence": candidate.confidence,
                **dict(candidate.properties),
            },
        )

def merge_kg_values(base: Any, patch: Any) -> Any:
    if isinstance(base, dict) and isinstance(patch, dict):
        merged = dict(base)
        for key, patch_value in patch.items():
            base_value = merged.get(key)
            if is_empty_value(base_value) and not is_empty_value(patch_value):
                merged[key] = patch_value
            elif isinstance(base_value, dict) and isinstance(patch_value, dict):
                merged[key] = merge_kg_values(base_value, patch_value)
        return merged
    return patch if is_empty_value(base) and not is_empty_value(patch) else base


def _add_relationship(
    output: dict[tuple[str, str, str], KnowledgeGraphRelationship],
    start_id: str,
    rel_type: str,
    end_id: str,
    properties: dict[str, Any],
) -> None:
    relationship = KnowledgeGraphRelationship(
        start_id=start_id,
        rel_type=rel_type,
        end_id=end_id,
        properties=_clean_properties(properties),
    )
    output[(start_id, rel_type, end_id)] = relationship


def _asset_items(value: Any) -> list[dict[str, Any]]:
    if is_empty_value(value):
        return []
    if isinstance(value, list):
        return [item for item in value if isinstance(item, dict)]
    if isinstance(value, dict):
        return [value]
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return []
        return _asset_items(parsed)
    return []


def _first_present(*values: Any) -> Any:
    for value in values:
        if not is_empty_value(value):
            return value
    return ""


def _clean_properties(properties: dict[str, Any]) -> dict[str, Any]:
    output: dict[str, Any] = {}
    for key, value in properties.items():
        normalized = _neo4j_property_value(value)
        if normalized is not None:
            output[str(key)] = normalized
    return output


def _neo4j_property_value(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, (list, tuple, set)):
        if all(item is None or isinstance(item, (str, int, float, bool)) for item in value):
            return [item for item in value if item is not None]
        return json.dumps(list(value), ensure_ascii=False)
    if isinstance(value, dict):
        return json.dumps(value, ensure_ascii=False)
    return str(value)
