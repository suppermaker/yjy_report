from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


ENTITY_LABELS: frozenset[str] = frozenset(
    {
        "EvaluationProject",
        "Report",
        "System",
        "PhysicalEnvironment",
        "PhysicalSecurityFacility",
        "CryptoProduct",
        "Server",
        "NetworkDevice",
        "DatabaseSystem",
        "Middleware",
        "BusinessApplication",
        "ImportantData",
        "ManagementDocument",
        "Person",
        "UserRole",
        "SecurityArea",
        "NetworkLink",
        "CryptoService",
        "CryptoApplication",
        "CryptoAlgorithm",
        "CryptoUsage",
        "SecurityRequirement",
        "ProductType",
        "DataCategory",
        "EvaluationCriterion",
        "ComplianceItem",
        "Finding",
        "Evidence",
        "Threat",
    }
)

RELATIONSHIP_TYPES: frozenset[str] = frozenset(
    {
        "HAS_REPORT",
        "HAS_TARGET_SYSTEM",
        "EVALUATES",
        "HAS_SECTION",
        "HAS_FIELD",
        "EXTRACTED_FROM",
        "HAS_PHYSICAL_ENVIRONMENT",
        "HAS_SECURITY_FACILITY",
        "HAS_CRYPTO_PRODUCT",
        "HAS_SERVER",
        "HAS_NETWORK_DEVICE",
        "USES_DATABASE",
        "HAS_APPLICATION",
        "HAS_IMPORTANT_DATA",
        "HAS_DOCUMENT",
        "HAS_PERSON",
        "HAS_USER_ROLE",
        "HAS_SECURITY_AREA",
        "HAS_NETWORK_LINK",
        "HAS_MIDDLEWARE",
        "USES_CRYPTO_SERVICE",
        "HAS_CRYPTO_APPLICATION",
        "DEPLOYED_IN",
        "DEPLOYED_ON",
        "STORED_ON",
        "STORED_IN",
        "BELONGS_TO",
        "CONNECTED_TO",
        "FROM_AREA",
        "TO_AREA",
        "PROTECTS_BOUNDARY",
        "HAS_COMPLIANCE_ITEM",
        "HAS_FINDING",
        "HAS_EVIDENCE",
        "BASED_ON",
        "SUPPORTED_BY",
        "USES_PRODUCT",
        "HAS_PRODUCT_TYPE",
        "USES_ALGORITHM",
        "HAS_USAGE",
        "SATISFIES",
        "PROTECTS_DATA",
        "PROTECTS_ASSET",
        "PROVIDES_SERVICE",
        "HAS_DATA_CATEGORY",
        "HAS_THREAT",
        "AFFECTS_ASSET",
        "AFFECTS_DATA",
        "MITIGATED_BY",
        "RELATED_TO_REQUIREMENT",
        "REGULATES",
        "RESPONSIBLE_FOR",
        "MANAGES",
        "OPERATES",
    }
)

ASSET_RELATIONSHIPS: dict[str, tuple[str, str]] = {
    "physical_environments": ("HAS_PHYSICAL_ENVIRONMENT", "PhysicalEnvironment"),
    "security_facilities": ("HAS_SECURITY_FACILITY", "PhysicalSecurityFacility"),
    "servers": ("HAS_SERVER", "Server"),
    "network_devices": ("HAS_NETWORK_DEVICE", "NetworkDevice"),
    "databases": ("USES_DATABASE", "DatabaseSystem"),
    "middlewares": ("HAS_MIDDLEWARE", "Middleware"),
    "business_applications": ("HAS_APPLICATION", "BusinessApplication"),
    "crypto_products": ("HAS_CRYPTO_PRODUCT", "CryptoProduct"),
    "important_data": ("HAS_IMPORTANT_DATA", "ImportantData"),
    "management_documents": ("HAS_DOCUMENT", "ManagementDocument"),
    "persons": ("HAS_PERSON", "Person"),
    "user_roles": ("HAS_USER_ROLE", "UserRole"),
    "security_areas": ("HAS_SECURITY_AREA", "SecurityArea"),
    "network_links": ("HAS_NETWORK_LINK", "NetworkLink"),
    "crypto_services": ("USES_CRYPTO_SERVICE", "CryptoService"),
    "crypto_applications": ("HAS_CRYPTO_APPLICATION", "CryptoApplication"),
}

CONTROLLED_QUERY_ACTIONS: frozenset[str] = frozenset(
    {
        "get_generation_context",
        "get_system_overview",
        "get_assets",
        "get_crypto_products",
        "get_important_data",
        "get_crypto_applications",
        "get_data_protection",
        "get_findings",
        "get_evidence",
        "search_entities",
        "get_chapter_context",
    }
)

EMPTY_PLACEHOLDER_VALUES: frozenset[str] = frozenset({"", "未提供", "未明确", "不涉及", "N/A", "NA", "无"})


class KnowledgeGraphNode(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(min_length=1)
    labels: list[str] = Field(min_length=1)
    primary_label: str = Field(min_length=1)
    properties: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_schema(self) -> "KnowledgeGraphNode":
        validate_node(self)
        return self


class KnowledgeGraphRelationship(BaseModel):
    model_config = ConfigDict(extra="forbid")

    start_id: str = Field(min_length=1)
    rel_type: str = Field(min_length=1)
    end_id: str = Field(min_length=1)
    properties: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_schema(self) -> "KnowledgeGraphRelationship":
        validate_relationship(self)
        return self


class KnowledgeGraphIngestPlan(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: str = Field(min_length=1)
    nodes: list[KnowledgeGraphNode] = Field(default_factory=list)
    relationships: list[KnowledgeGraphRelationship] = Field(default_factory=list)
    issues: list[dict[str, Any]] = Field(default_factory=list)


def validate_node(node: KnowledgeGraphNode) -> None:
    unknown_labels = sorted(set(node.labels).difference(ENTITY_LABELS | {"Entity"}))
    if unknown_labels:
        raise ValueError(f"unknown Neo4j labels: {unknown_labels}")
    if node.primary_label not in ENTITY_LABELS:
        raise ValueError(f"unknown Neo4j primary label: {node.primary_label}")
    if node.primary_label not in node.labels:
        raise ValueError("primary_label must be present in labels")


def validate_relationship(relationship: KnowledgeGraphRelationship) -> None:
    if relationship.rel_type not in RELATIONSHIP_TYPES:
        raise ValueError(f"unknown Neo4j relationship type: {relationship.rel_type}")


def is_empty_value(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() in EMPTY_PLACEHOLDER_VALUES
    if isinstance(value, (list, tuple, set, dict)):
        return len(value) == 0
    return False


def normalize_key(value: Any) -> str:
    text = str(value or "").strip().lower()
    text = re.sub(r"\s+", "", text)
    text = re.sub(r"[\-_（）()【】\[\]<>《》:：/\\]+", "", text)
    return text or "unknown"


def snake(value: str) -> str:
    value = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", value)
    value = re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", value)
    return value.lower()


def stable_instance_id(workspace_id: str, entity_type: str, name: Any) -> str:
    return f"{normalize_key(workspace_id)}:{snake(entity_type)}:{normalize_key(name)}"
