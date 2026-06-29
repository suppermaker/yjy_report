from __future__ import annotations

import logging
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from crypto_agent_domain.report.domain.knowledge_graph import (
    ASSET_RELATIONSHIPS,
    KnowledgeGraphCandidateExtraction,
    CONTROLLED_QUERY_ACTIONS,
    KnowledgeGraphIngestPlan,
    build_ingest_plan_from_report_data,
    chapter_context_keys,
    collect_quality_flags,
    merge_kg_values,
)
from crypto_agent_domain.report.integrations.knowledge_graph import (
    KnowledgeGraphSettings,
    Neo4jKnowledgeGraphClient,
    knowledge_graph_settings_from_env,
)

from ..lifecycle import ErrorCode, QualityGateResult, ReportSession, ServiceResult
from ..lifecycle.errors import sanitize_error_details

LOGGER = logging.getLogger("crypto_agent.report.knowledge_graph")

GLOBAL_NODE_CONSTRAINT_KEYS: dict[str, str] = {
    "CryptoAlgorithm": "name",
    "CryptoUsage": "name",
    "SecurityRequirement": "name",
    "ProductType": "code",
    "DataCategory": "code",
    "EvaluationCriterion": "code",
    "Threat": "code",
}


class KnowledgeGraphQueryInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: str = Field(min_length=1)
    workspace_id: str | None = None
    report_id: str | None = None
    system_id: str | None = None
    chapter_id: str | None = None
    query: str | None = None


class KnowledgeGraphIngestInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    key_info: dict[str, Any] = Field(default_factory=dict)
    core_info: dict[str, Any] = Field(default_factory=dict)
    system_key_info_chapter2: dict[str, Any] = Field(default_factory=dict)
    evidence_ids: list[str] = Field(default_factory=list)
    report_id: str | None = None
    project_id: str | None = None
    candidate_extraction: KnowledgeGraphCandidateExtraction | dict[str, Any] | None = None


class KnowledgeGraphService:
    def __init__(
        self,
        *,
        settings: KnowledgeGraphSettings | None = None,
        client: Any = None,
    ) -> None:
        self.settings = settings or knowledge_graph_settings_from_env()
        self.client = client or (Neo4jKnowledgeGraphClient(self.settings) if self.settings.enabled else None)

    def is_enabled(self) -> bool:
        return bool(self.settings.enabled and self.client is not None)

    def ingest_report_materials(
        self,
        session: ReportSession,
        payload: KnowledgeGraphIngestInput,
    ) -> ServiceResult:
        if not self.is_enabled():
            return ServiceResult(
                status="succeeded",
                gate_results=[QualityGateResult(gate="context", passed=True, message="knowledge graph disabled")],
                data={"kg_status": "disabled"},
            )
        try:
            workspace_id = session.thread_id
            plan = build_ingest_plan_from_report_data(
                workspace_id=workspace_id,
                thread_id=session.thread_id,
                owner_user_id=session.owner_user_id,
                key_info=payload.key_info,
                core_info=payload.core_info,
                system_key_info_chapter2=payload.system_key_info_chapter2,
                evidence_ids=payload.evidence_ids,
                report_id=payload.report_id,
                project_id=payload.project_id,
                candidate_extraction=payload.candidate_extraction,
            )
            result = self.client.execute_write(lambda tx: _upsert_plan(tx, plan))
            return ServiceResult(
                status="succeeded",
                gate_results=[QualityGateResult(gate="context", passed=True, message="knowledge graph ingested")],
                data={
                    "kg_status": "ingested",
                    "workspace_id": workspace_id,
                    "node_count": result["node_count"],
                    "relationship_count": result["relationship_count"],
                    "issues": plan.issues,
                },
            )
        except Exception as exc:
            return _failed_result(exc, "knowledge graph ingest failed")

    def query(self, session: ReportSession, payload: KnowledgeGraphQueryInput) -> ServiceResult:
        if payload.action not in CONTROLLED_QUERY_ACTIONS:
            return ServiceResult(
                status="failed",
                gate_results=[
                    QualityGateResult(
                        gate="context",
                        passed=False,
                        message="unknown knowledge graph query action",
                        error_code=ErrorCode.SCHEMA_MISMATCH,
                    )
                ],
                error_code=ErrorCode.SCHEMA_MISMATCH,
                message="unknown knowledge graph query action",
            )
        if not self.is_enabled():
            return ServiceResult(
                status="succeeded",
                gate_results=[QualityGateResult(gate="context", passed=True, message="knowledge graph disabled")],
                data={"kg_status": "disabled", "result": {}},
            )
        try:
            workspace_id = payload.workspace_id or session.thread_id
            data = self.client.execute_read(lambda tx: _query_action(tx, payload, workspace_id))
            return ServiceResult(
                status="succeeded",
                gate_results=[QualityGateResult(gate="context", passed=True, message="knowledge graph queried")],
                data={"kg_status": "queried", "result": data},
            )
        except Exception as exc:
            return _failed_result(exc, "knowledge graph query failed")

    def supplement_generation_context(self, session: ReportSession, data: dict[str, Any]) -> dict[str, Any]:
        if not self.is_enabled():
            return data
        query_result = self.query(session, KnowledgeGraphQueryInput(action="get_generation_context"))
        if query_result.status != "succeeded":
            return data
        kg_context = dict(query_result.data.get("result") or {})
        if not kg_context:
            return data
        supplemented = dict(data)
        supplemented["key_info"] = merge_kg_values(supplemented.get("key_info", {}), kg_context.get("key_info", {}))
        supplemented["core_info"] = merge_kg_values(supplemented.get("core_info", {}), kg_context.get("core_info", {}))
        supplemented["key_info_chapter"] = merge_kg_values(
            supplemented.get("key_info_chapter", {}),
            kg_context.get("key_info_chapter", {}),
        )
        supplemented["system_key_info_chapter2"] = merge_kg_values(
            supplemented.get("system_key_info_chapter2", {}),
            kg_context.get("system_key_info_chapter2", {}),
        )
        supplemented.setdefault("collection_source", data.get("collection_source") or "session")
        supplemented["kg_supplemented"] = True
        return supplemented


def _upsert_plan(tx: Any, plan: KnowledgeGraphIngestPlan) -> dict[str, int]:
    node_matches = {_node_match_key(node): _node_match(node) for node in plan.nodes}
    for node in plan.nodes:
        match = node_matches[node.id]
        labels = ":".join(_safe_label(label) for label in match["labels"])
        tx.run(
            f"MERGE (n:{labels} {{{match['property_key']}: $property_value}}) SET n += $properties",
            property_value=match["property_value"],
            properties=_node_upsert_properties(node, match),
        )
    for relationship in plan.relationships:
        rel_type = _safe_relationship(relationship.rel_type)
        start_match = node_matches.get(relationship.start_id, _id_match(relationship.start_id))
        end_match = node_matches.get(relationship.end_id, _id_match(relationship.end_id))
        start_label = f":{_safe_label(start_match['primary_label'])}" if start_match.get("primary_label") else ""
        end_label = f":{_safe_label(end_match['primary_label'])}" if end_match.get("primary_label") else ""
        tx.run(
            f"""
            MATCH (start{start_label} {{{start_match['property_key']}: $start_value}})
            MATCH (end{end_label} {{{end_match['property_key']}: $end_value}})
            MERGE (start)-[relationship:{rel_type}]->(end)
            SET relationship += $properties
            """,
            start_value=start_match["property_value"],
            end_value=end_match["property_value"],
            properties=relationship.properties,
        )
    return {"node_count": len(plan.nodes), "relationship_count": len(plan.relationships)}


SCOPED_GLOBAL_NODE_PROPERTIES: frozenset[str] = frozenset(
    {
        "id",
        "workspace_id",
        "thread_id",
        "owner_user_id",
        "report_id",
        "project_id",
        "system_id",
        "source_text",
        "source_section",
        "confidence",
        "quality_flags",
    }
)


def _node_upsert_properties(node: Any, match: dict[str, Any]) -> dict[str, Any]:
    if GLOBAL_NODE_CONSTRAINT_KEYS.get(node.primary_label) == match.get("property_key"):
        return {
            key: value
            for key, value in dict(node.properties).items()
            if key not in SCOPED_GLOBAL_NODE_PROPERTIES
        }
    return node.properties


def _node_match_key(node: Any) -> str:
    return str(node.id)


def _node_match(node: Any) -> dict[str, Any]:
    constraint_key = GLOBAL_NODE_CONSTRAINT_KEYS.get(node.primary_label)
    if constraint_key and node.properties.get(constraint_key) not in (None, ""):
        return {
            "labels": [node.primary_label],
            "primary_label": node.primary_label,
            "property_key": constraint_key,
            "property_value": node.properties[constraint_key],
        }
    return _id_match(node.id, primary_label=node.primary_label, labels=node.labels)


def _id_match(node_id: str, *, primary_label: str | None = None, labels: list[str] | None = None) -> dict[str, Any]:
    return {
        "labels": labels or ([primary_label] if primary_label else []),
        "primary_label": primary_label,
        "property_key": "id",
        "property_value": node_id,
    }


def _query_action(tx: Any, payload: KnowledgeGraphQueryInput, workspace_id: str) -> dict[str, Any]:
    if payload.action == "get_generation_context":
        return _generation_context(tx, workspace_id)
    if payload.action == "get_system_overview":
        return {"system": _system(tx, workspace_id)}
    if payload.action == "get_assets":
        return {"assets": _assets(tx, workspace_id)}
    if payload.action == "get_chapter_context":
        return _chapter_context(tx, workspace_id, payload.chapter_id or "")
    if payload.action == "search_entities":
        return {"entities": _search_entities(tx, workspace_id, payload.query or "")}
    if payload.action in {
        "get_crypto_products",
        "get_important_data",
        "get_crypto_applications",
        "get_data_protection",
        "get_findings",
        "get_evidence",
    }:
        return _typed_context(tx, workspace_id, payload.action)
    return {}


def _generation_context(tx: Any, workspace_id: str) -> dict[str, Any]:
    system = _system(tx, workspace_id)
    assets = _assets(tx, workspace_id)
    crypto_products = _crypto_products(tx, workspace_id)
    important_data = _important_data(tx, workspace_id)
    crypto_applications = _crypto_applications(tx, workspace_id)
    data_protection = _data_protection(tx, workspace_id)
    findings_bundle = _findings_and_evidence(tx, workspace_id)
    evidences = _evidence(tx, workspace_id)
    quality_flags = collect_quality_flags(
        system,
        assets,
        crypto_products,
        important_data,
        crypto_applications,
        data_protection,
        findings_bundle.get("findings", []),
        evidences,
    )
    key_info: dict[str, Any] = {}
    core_info: dict[str, Any] = {}
    key_info_chapter: dict[str, Any] = {}
    system_key_info_chapter2: dict[str, Any] = {}
    if system:
        key_info.update(
            {
                "系统名称": system.get("name"),
                "部署环境": system.get("deployment_env"),
                "主要功能": system.get("description"),
                "网络结构": system.get("network_architecture"),
                "服务器部署": system.get("server_deployment"),
                "安全区域": system.get("security_area"),
            }
        )
        core_info.update(
            {
                "bSystemName": system.get("name"),
                "bServiceScope": system.get("service_scope"),
                "bServiceField": system.get("business_domain"),
                "bNetType": system.get("network_type"),
                "bNetCoverage": system.get("network_coverage"),
            }
        )
    key_info_chapter["system_info_table"] = {key: value for key, value in key_info.items() if value}
    for asset_key, items in assets.items():
        if not items:
            continue
        chapter_id, field_name = _chapter2_location_for_asset_key(asset_key)
        system_key_info_chapter2.setdefault(chapter_id, {})
        system_key_info_chapter2[chapter_id][field_name] = items
    return {
        "system": system,
        "assets": assets,
        "crypto_products": crypto_products,
        "important_data": important_data,
        "crypto_applications": crypto_applications,
        "data_protection": data_protection,
        "findings": findings_bundle.get("findings", []),
        "evidences": evidences,
        "quality_flags": quality_flags,
        "key_info": {key: value for key, value in key_info.items() if value},
        "core_info": {key: value for key, value in core_info.items() if value},
        "key_info_chapter": key_info_chapter,
        "system_key_info_chapter2": system_key_info_chapter2,
    }


def _system(tx: Any, workspace_id: str) -> dict[str, Any]:
    record = tx.run(
        """
        MATCH (system:System {workspace_id: $workspace_id})
        RETURN system
        ORDER BY coalesce(system.updated_at, system.created_at, system.name)
        LIMIT 1
        """,
        workspace_id=workspace_id,
    ).single()
    return _node_properties(record["system"]) if record else {}


def _assets(tx: Any, workspace_id: str) -> dict[str, list[dict[str, Any]]]:
    output = {key: [] for key in ASSET_RELATIONSHIPS}
    rel_to_key = {relationship: key for key, (relationship, _) in ASSET_RELATIONSHIPS.items()}
    records = tx.run(
        """
        MATCH (:System {workspace_id: $workspace_id})-[relationship]->(node)
        WHERE type(relationship) IN $relationship_types
        RETURN type(relationship) AS relationship_type, node
        ORDER BY coalesce(node.sort_order, node.name, node.id)
        """,
        workspace_id=workspace_id,
        relationship_types=list(rel_to_key),
    )
    for record in records:
        key = rel_to_key.get(record["relationship_type"])
        if key:
            output[key].append(_node_properties(record["node"]))
    return output


def _chapter_context(tx: Any, workspace_id: str, chapter_id: str) -> dict[str, Any]:
    full_context = _generation_context(tx, workspace_id)
    selected_keys = chapter_context_keys(chapter_id)
    context = {"chapter_id": chapter_id, "context_keys": list(selected_keys)}
    for key in selected_keys:
        if key == "crypto":
            context["crypto_products"] = full_context.get("crypto_products", [])
            context["crypto_applications"] = full_context.get("crypto_applications", [])
            continue
        if key == "evidence":
            context["evidences"] = full_context.get("evidences", [])
            continue
        if key in full_context:
            context[key] = full_context[key]
    return context


def _typed_context(tx: Any, workspace_id: str, action: str) -> dict[str, Any]:
    if action == "get_data_protection":
        return {"data_protection": _data_protection(tx, workspace_id)}
    if action == "get_crypto_products":
        return {"crypto_products": _crypto_products(tx, workspace_id)}
    if action == "get_important_data":
        return {"important_data": _important_data(tx, workspace_id)}
    if action == "get_crypto_applications":
        return {"crypto_applications": _crypto_applications(tx, workspace_id)}
    if action == "get_findings":
        return _findings_and_evidence(tx, workspace_id)
    if action == "get_evidence":
        return {"evidences": _evidence(tx, workspace_id)}
    return {}


def _crypto_products(tx: Any, workspace_id: str) -> list[dict[str, Any]]:
    records = tx.run(
        """
        MATCH (system:System {workspace_id: $workspace_id})
        MATCH (system)-[:HAS_CRYPTO_PRODUCT]->(product:CryptoProduct)
        OPTIONAL MATCH (product)-[:HAS_PRODUCT_TYPE]->(product_type:ProductType)
        OPTIONAL MATCH (product)-[:USES_ALGORITHM]->(algorithm:CryptoAlgorithm)
        OPTIONAL MATCH (product)-[:HAS_USAGE]->(usage:CryptoUsage)
        WITH product,
             collect(DISTINCT product_type) AS product_types,
             collect(DISTINCT algorithm) AS algorithms,
             collect(DISTINCT usage) AS usages
        RETURN product, product_types, algorithms, usages
        ORDER BY coalesce(product.name, product.id)
        """,
        workspace_id=workspace_id,
    )
    output: list[dict[str, Any]] = []
    for record in records:
        item = _node_properties(record["product"])
        item["product_types"] = [_node_properties(node) for node in record["product_types"] if node is not None]
        item["algorithms"] = [_node_properties(node) for node in record["algorithms"] if node is not None]
        item["usages"] = [_node_properties(node) for node in record["usages"] if node is not None]
        output.append(item)
    return output


def _important_data(tx: Any, workspace_id: str) -> list[dict[str, Any]]:
    records = tx.run(
        """
        MATCH (system:System {workspace_id: $workspace_id})
        MATCH (system)-[:HAS_IMPORTANT_DATA]->(data:ImportantData)
        OPTIONAL MATCH (data)-[:HAS_DATA_CATEGORY]->(category:DataCategory)
        OPTIONAL MATCH (data)-[:BELONGS_TO]->(application:BusinessApplication)
        OPTIONAL MATCH (data)-[:STORED_ON]->(server:Server)
        OPTIONAL MATCH (data)-[:STORED_IN]->(database:DatabaseSystem)
        WITH data,
             collect(DISTINCT category) AS categories,
             collect(DISTINCT application) AS applications,
             collect(DISTINCT server) AS servers,
             collect(DISTINCT database) AS databases
        RETURN data, categories, applications, servers, databases
        ORDER BY coalesce(data.name, data.id)
        """,
        workspace_id=workspace_id,
    )
    output: list[dict[str, Any]] = []
    for record in records:
        item = _node_properties(record["data"])
        item["data_categories"] = [_node_properties(node) for node in record["categories"] if node is not None]
        item["business_applications"] = [_node_properties(node) for node in record["applications"] if node is not None]
        item["servers"] = [_node_properties(node) for node in record["servers"] if node is not None]
        item["databases"] = [_node_properties(node) for node in record["databases"] if node is not None]
        output.append(item)
    return output


def _crypto_applications(tx: Any, workspace_id: str) -> list[dict[str, Any]]:
    records = tx.run(
        """
        MATCH (system:System {workspace_id: $workspace_id})
        MATCH (system)-[:HAS_CRYPTO_APPLICATION]->(application:CryptoApplication)
        OPTIONAL MATCH (application)-[:USES_PRODUCT]->(product:CryptoProduct)
        OPTIONAL MATCH (application)-[:USES_ALGORITHM]->(algorithm:CryptoAlgorithm)
        OPTIONAL MATCH (application)-[:HAS_USAGE]->(usage:CryptoUsage)
        OPTIONAL MATCH (application)-[:SATISFIES]->(requirement:SecurityRequirement)
        OPTIONAL MATCH (application)-[:PROTECTS_DATA]->(data:ImportantData)
        WITH application,
             collect(DISTINCT product) AS products,
             collect(DISTINCT algorithm) AS algorithms,
             collect(DISTINCT usage) AS usages,
             collect(DISTINCT requirement) AS requirements,
             collect(DISTINCT data) AS protected_data
        RETURN application, products, algorithms, usages, requirements, protected_data
        ORDER BY coalesce(application.name, application.id)
        """,
        workspace_id=workspace_id,
    )
    output: list[dict[str, Any]] = []
    for record in records:
        item = _node_properties(record["application"])
        item["products"] = [_node_properties(node) for node in record["products"] if node is not None]
        item["algorithms"] = [_node_properties(node) for node in record["algorithms"] if node is not None]
        item["usages"] = [_node_properties(node) for node in record["usages"] if node is not None]
        item["requirements"] = [_node_properties(node) for node in record["requirements"] if node is not None]
        item["protected_data"] = [_node_properties(node) for node in record["protected_data"] if node is not None]
        output.append(item)
    return output


def _data_protection(tx: Any, workspace_id: str) -> dict[str, Any]:
    records = tx.run(
        """
        MATCH (:System {workspace_id: $workspace_id})-[:HAS_CRYPTO_APPLICATION]->(application:CryptoApplication)
        MATCH (application)-[protection]->(protected)
        WHERE type(protection) IN ['PROTECTS_DATA', 'PROTECTS_ASSET']
        OPTIONAL MATCH (application)-[context_relationship]->(context)
        WHERE type(context_relationship) IN ['USES_PRODUCT', 'USES_ALGORITHM', 'HAS_USAGE', 'SATISFIES']
        WITH application, protected, protection,
             collect(DISTINCT context) AS context_nodes,
             collect(DISTINCT context_relationship) AS context_relationships
        RETURN [application, protected] + context_nodes AS nodes,
               [protection] + context_relationships AS relationships
        """,
        workspace_id=workspace_id,
    )
    nodes: list[Any] = []
    relationships: list[Any] = []
    for record in records:
        nodes.extend([node for node in record["nodes"] if node is not None])
        relationships.extend([rel for rel in record["relationships"] if rel is not None])
    return {"nodes": _unique_nodes(nodes), "relationships": _unique_relationships(relationships)}


def _findings_and_evidence(tx: Any, workspace_id: str) -> dict[str, Any]:
    records = tx.run(
        """
        MATCH (report:Report {workspace_id: $workspace_id})-[:HAS_FINDING]->(finding:Finding)
        OPTIONAL MATCH (item:ComplianceItem)-[:HAS_FINDING]->(finding)
        OPTIONAL MATCH (finding)-[:SUPPORTED_BY]->(evidence:Evidence)
        WITH finding,
             collect(DISTINCT item) AS compliance_items,
             collect(DISTINCT evidence) AS evidences
        RETURN finding, compliance_items, evidences
        ORDER BY coalesce(finding.severity, ''), coalesce(finding.name, finding.id)
        """,
        workspace_id=workspace_id,
    )
    findings: list[dict[str, Any]] = []
    evidence_by_id: dict[str, dict[str, Any]] = {}
    for record in records:
        item = _node_properties(record["finding"])
        item["compliance_items"] = [_node_properties(node) for node in record["compliance_items"] if node is not None]
        item["evidences"] = [_node_properties(node) for node in record["evidences"] if node is not None]
        findings.append(item)
        for evidence in item["evidences"]:
            evidence_id = str(evidence.get("id") or evidence.get("name") or len(evidence_by_id))
            evidence_by_id[evidence_id] = evidence
    for evidence in _evidence(tx, workspace_id):
        evidence_id = str(evidence.get("id") or evidence.get("name") or len(evidence_by_id))
        evidence_by_id[evidence_id] = evidence
    return {"findings": findings, "evidences": list(evidence_by_id.values())}


def _evidence(tx: Any, workspace_id: str) -> list[dict[str, Any]]:
    records = tx.run(
        """
        MATCH (:Report {workspace_id: $workspace_id})-[:HAS_EVIDENCE]->(evidence:Evidence)
        RETURN evidence
        ORDER BY coalesce(evidence.name, evidence.id)
        """,
        workspace_id=workspace_id,
    )
    return [_node_properties(record["evidence"]) for record in records]


def _search_entities(tx: Any, workspace_id: str, query: str) -> list[dict[str, Any]]:
    records = tx.run(
        """
        MATCH (node:Entity {workspace_id: $workspace_id})
        WHERE toLower(coalesce(node.name, node.id, "")) CONTAINS toLower($query)
        RETURN node
        ORDER BY coalesce(node.name, node.id)
        LIMIT 20
        """,
        workspace_id=workspace_id,
        query=query,
    )
    return [_node_properties(record["node"]) for record in records]


def _relationship_properties(relationship: Any) -> dict[str, Any]:
    if relationship is None:
        return {}
    properties = {str(key): value for key, value in dict(relationship).items()}
    properties["type"] = relationship.type
    properties["start_id"] = _node_stable_id(relationship.start_node)
    properties["end_id"] = _node_stable_id(relationship.end_node)
    return properties


def _node_stable_id(node: Any) -> str | None:
    if node is None:
        return None
    properties = dict(node)
    value = properties.get("id") or properties.get("code") or properties.get("name")
    return str(value) if value is not None else str(node.element_id)


def _unique_nodes(nodes: list[Any]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for node in nodes:
        key = str(node.element_id)
        if key in seen:
            continue
        seen.add(key)
        output.append(_node_properties(node))
    return output


def _unique_relationships(relationships: list[Any]) -> list[dict[str, Any]]:
    seen: set[str] = set()
    output: list[dict[str, Any]] = []
    for relationship in relationships:
        key = str(relationship.element_id)
        if key in seen:
            continue
        seen.add(key)
        output.append(_relationship_properties(relationship))
    return output


def _node_properties(node: Any) -> dict[str, Any]:
    if node is None:
        return {}
    properties = {str(key): value for key, value in dict(node).items()}
    try:
        properties["labels"] = sorted(node.labels)
    except Exception:
        pass
    return properties


def _chapter2_location_for_asset_key(asset_key: str) -> tuple[str, str]:
    mapping = {
        "physical_environments": ("section_2_4_1", "dSystemAssetPhysicalEnvironment"),
        "security_facilities": ("section_2_4_2", "dSystemAssetSecurityFacilities"),
        "crypto_products": ("section_2_4_3", "dSystemAssetPasswordProducts"),
        "servers": ("section_2_4_4", "dSystemAssetServers"),
        "network_devices": ("section_2_4_5", "dSystemAssetNetworkSecurityDevices"),
        "databases": ("section_2_4_6", "dSystemAssetDatabaseManagementSystem"),
        "business_applications": ("section_2_4_7", "dSystemAssetCriticalBusinessApplications"),
        "important_data": ("section_2_4_8", "dSystemAssetSystemImportantData"),
        "management_documents": ("section_2_4_9", "dSystemAssetSecurityManagementDocuments"),
        "persons": ("section_2_4_10", "dSystemAssetPersonnelManagement"),
        "crypto_services": ("section_2_5", "eSystemAssetPasswordServiceProvider"),
    }
    return mapping.get(asset_key, ("section_2", asset_key))


def _safe_label(value: str) -> str:
    if not value.replace("_", "").isalnum():
        raise ValueError(f"unsafe Neo4j label: {value}")
    return value


def _safe_relationship(value: str) -> str:
    if not value.replace("_", "").isalnum():
        raise ValueError(f"unsafe Neo4j relationship type: {value}")
    return value


def _failed_result(exc: Exception, message: str) -> ServiceResult:
    LOGGER.exception("[knowledge_graph] %s", message)
    details = sanitize_error_details({"error_class": type(exc).__name__, "gate": "context"})
    return ServiceResult(
        status="failed",
        gate_results=[
            QualityGateResult(
                gate="context",
                passed=False,
                message=message,
                error_code=ErrorCode.EXTERNAL_SERVICE_FAILED,
                error_details=details,
            )
        ],
        error_code=ErrorCode.EXTERNAL_SERVICE_FAILED,
        error_details=details,
        message=message,
    )
