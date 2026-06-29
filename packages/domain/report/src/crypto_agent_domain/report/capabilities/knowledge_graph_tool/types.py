from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class KnowledgeGraphToolInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    action: Literal[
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
    ]
    workspace_id: str | None = None
    report_id: str | None = None
    system_id: str | None = None
    chapter_id: str | None = None
    query: str | None = None


class KnowledgeGraphToolOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["succeeded", "failed"]
    kg_status: str = ""
    result: dict[str, Any] = Field(default_factory=dict)
    message: str = ""
