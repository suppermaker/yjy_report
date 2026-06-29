from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from crypto_agent_domain.report.domain.knowledge_graph.candidate import KnowledgeGraphCandidateExtraction


class KnowledgeGraphExtractIssue(BaseModel):
    model_config = ConfigDict(extra="ignore")

    stage: str
    chunk_index: int | None = None
    message: str
    raw_preview: str = ""


class KnowledgeGraphExtractInput(BaseModel):
    model_config = ConfigDict(extra="ignore")

    text_chunks: list[str] = Field(default_factory=list)
    system_name: str = ""
    max_chunks: int | None = Field(default=None, ge=1)


class KnowledgeGraphExtractOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    extraction: KnowledgeGraphCandidateExtraction = Field(default_factory=KnowledgeGraphCandidateExtraction)
    issues: list[KnowledgeGraphExtractIssue] = Field(default_factory=list)
    validation_issues: list[dict[str, Any]] = Field(default_factory=list)
