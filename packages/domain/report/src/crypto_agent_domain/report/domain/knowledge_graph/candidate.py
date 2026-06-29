from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .schema import ENTITY_LABELS, RELATIONSHIP_TYPES, is_empty_value


SYSTEM_REF = "system"
ALLOWED_CANDIDATE_LABELS: frozenset[str] = ENTITY_LABELS - {"Report", "EvaluationProject", "Evidence"}
ALLOWED_CANDIDATE_PROPERTIES: dict[str, frozenset[str]] = {
    "System": frozenset(
        {
            "name",
            "deployment_env",
            "description",
            "network_architecture",
            "server_deployment",
            "security_area",
            "service_scope",
            "business_domain",
            "network_type",
            "network_coverage",
            "service_object",
            "is_running",
            "running_start_time",
            "security_level",
            "classified_level",
        }
    ),
    "PhysicalEnvironment": frozenset({"name", "location", "importance_level", "remark", "sort_order"}),
    "PhysicalSecurityFacility": frozenset(
        {"name", "model", "environment", "remark", "sort_order", "importance_level", "security_requirements", "is_evaluation"}
    ),
    "CryptoProduct": frozenset(
        {"name", "vendor", "model", "certificate_no", "algorithm_names", "quantity", "purpose", "remark", "sort_order", "is_evaluation"}
    ),
    "Server": frozenset(
        {"name", "vendor", "model", "os_version", "is_virtual", "purpose", "quantity", "remark", "sort_order", "importance_level", "is_evaluation"}
    ),
    "NetworkDevice": frozenset(
        {"name", "vendor", "model", "purpose", "quantity", "remark", "sort_order", "importance_level", "is_evaluation"}
    ),
    "DatabaseSystem": frozenset({"name", "version", "deploy_location", "main_function", "remark", "sort_order", "importance_level", "is_evaluation"}),
    "Middleware": frozenset({"name", "version", "deploy_location", "main_function", "remark", "sort_order", "importance_level", "is_evaluation"}),
    "BusinessApplication": frozenset({"name", "version", "deploy_location", "main_function", "remark", "sort_order"}),
    "ImportantData": frozenset(
        {"name", "business_application_name", "storage_location", "description", "remark", "sort_order", "is_evaluation", "security_needs"}
    ),
    "ManagementDocument": frozenset({"name", "main_content", "sort_order"}),
    "Person": frozenset({"name", "role", "responsibility", "contact", "sort_order"}),
    "UserRole": frozenset({"name", "role", "responsibility", "remark"}),
    "SecurityArea": frozenset({"name", "description", "remark"}),
    "NetworkLink": frozenset({"name", "description", "bandwidth", "remark"}),
    "CryptoService": frozenset({"name", "provider", "service_type", "remark", "sort_order"}),
    "CryptoApplication": frozenset({"name", "scenario", "purpose", "description", "remark", "sort_order"}),
    "CryptoAlgorithm": frozenset({"name", "algorithm_type", "standard", "remark"}),
    "CryptoUsage": frozenset({"name", "usage", "scenario", "remark"}),
    "SecurityRequirement": frozenset({"name", "code", "description", "remark"}),
    "ProductType": frozenset({"name", "description", "remark"}),
    "DataCategory": frozenset({"name", "description", "remark"}),
    "EvaluationCriterion": frozenset({"name", "code", "description", "remark"}),
    "ComplianceItem": frozenset({"name", "code", "description", "result", "remark"}),
    "Finding": frozenset({"name", "description", "severity", "remark"}),
    "Threat": frozenset({"name", "description", "severity", "remark"}),
}


class KnowledgeGraphCandidateEntity(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ref: str = Field(min_length=1)
    label: str = Field(min_length=1)
    name: str = Field(min_length=1)
    properties: dict[str, Any] = Field(default_factory=dict)
    source_text: str = Field(min_length=1)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_candidate(self) -> "KnowledgeGraphCandidateEntity":
        if self.label not in ALLOWED_CANDIDATE_LABELS:
            raise ValueError(f"unknown or unsupported candidate label: {self.label}")
        if is_empty_value(self.name):
            raise ValueError("candidate entity name is required")
        allowed = ALLOWED_CANDIDATE_PROPERTIES.get(self.label, frozenset({"name"}))
        unknown = sorted(set(self.properties).difference(allowed))
        if unknown:
            raise ValueError(f"unknown properties for {self.label}: {unknown}")
        if "name" in self.properties and not is_empty_value(self.properties.get("name")):
            raise ValueError("candidate entity properties must not duplicate top-level name")
        return self


class KnowledgeGraphCandidateRelationship(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_ref: str = Field(min_length=1)
    rel_type: str = Field(min_length=1)
    end_ref: str = Field(min_length=1)
    properties: dict[str, Any] = Field(default_factory=dict)
    source_text: str = Field(min_length=1)
    confidence: float = Field(default=1.0, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def validate_candidate(self) -> "KnowledgeGraphCandidateRelationship":
        if self.rel_type not in RELATIONSHIP_TYPES:
            raise ValueError(f"unknown relationship type: {self.rel_type}")
        if self.start_ref == self.end_ref:
            raise ValueError("candidate relationship endpoints must be different")
        if is_empty_value(self.source_text):
            raise ValueError("candidate relationship source_text is required")
        return self


class KnowledgeGraphCandidateIssue(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str = Field(min_length=1)
    message: str = Field(min_length=1)
    source_text: str = ""


class KnowledgeGraphCandidateExtraction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    entities: list[KnowledgeGraphCandidateEntity] = Field(default_factory=list)
    relationships: list[KnowledgeGraphCandidateRelationship] = Field(default_factory=list)
    issues: list[KnowledgeGraphCandidateIssue] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_relationship_refs(self) -> "KnowledgeGraphCandidateExtraction":
        refs = {SYSTEM_REF, *(entity.ref for entity in self.entities)}
        for relationship in self.relationships:
            missing = [ref for ref in (relationship.start_ref, relationship.end_ref) if ref not in refs]
            if missing:
                raise ValueError(f"candidate relationship references unknown entities: {missing}")
        return self


def parse_candidate_extraction(value: Any) -> tuple[KnowledgeGraphCandidateExtraction, list[dict[str, Any]]]:
    if not isinstance(value, dict):
        return KnowledgeGraphCandidateExtraction(), [
            {"type": "invalid_candidate_payload", "message": f"expected object, got {type(value).__name__}"}
        ]
    valid_entities: list[KnowledgeGraphCandidateEntity] = []
    valid_relationships: list[KnowledgeGraphCandidateRelationship] = []
    valid_issues: list[KnowledgeGraphCandidateIssue] = []
    issues: list[dict[str, Any]] = []
    for index, raw_entity in enumerate(_list_items(value.get("entities"))):
        try:
            valid_entities.append(KnowledgeGraphCandidateEntity.model_validate(raw_entity))
        except Exception as exc:
            issues.append({"type": "invalid_candidate_entity", "index": index, "message": str(exc)})
    refs = {SYSTEM_REF, *(entity.ref for entity in valid_entities)}
    for index, raw_relationship in enumerate(_list_items(value.get("relationships"))):
        try:
            relationship = KnowledgeGraphCandidateRelationship.model_validate(raw_relationship)
        except Exception as exc:
            issues.append({"type": "invalid_candidate_relationship", "index": index, "message": str(exc)})
            continue
        missing = [ref for ref in (relationship.start_ref, relationship.end_ref) if ref not in refs]
        if missing:
            issues.append(
                {
                    "type": "candidate_relationship_unknown_endpoint",
                    "index": index,
                    "relationship": relationship.model_dump(mode="json"),
                    "missing_refs": missing,
                }
            )
            continue
        valid_relationships.append(relationship)
    for raw_issue in _list_items(value.get("issues")):
        try:
            valid_issues.append(KnowledgeGraphCandidateIssue.model_validate(raw_issue))
        except Exception as exc:
            issues.append({"type": "invalid_candidate_issue", "message": str(exc)})
    return KnowledgeGraphCandidateExtraction(
        entities=valid_entities,
        relationships=valid_relationships,
        issues=valid_issues,
    ), issues


def _list_items(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]
