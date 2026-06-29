from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dotenv import dotenv_values


REPORT_KG_ENABLED_ENV = "REPORT_KG_ENABLED"
REPORT_KG_NEO4J_URI_ENV = "REPORT_KG_NEO4J_URI"
REPORT_KG_NEO4J_USERNAME_ENV = "REPORT_KG_NEO4J_USERNAME"
REPORT_KG_NEO4J_PASSWORD_ENV = "REPORT_KG_NEO4J_PASSWORD"
REPORT_KG_NEO4J_DATABASE_ENV = "REPORT_KG_NEO4J_DATABASE"


@dataclass(frozen=True)
class KnowledgeGraphSettings:
    enabled: bool = False
    uri: str = "bolt://localhost:7687"
    username: str = "neo4j"
    password: str = ""
    database: str = "neo4j"


def knowledge_graph_settings_from_env(config: dict[str, Any] | None = None) -> KnowledgeGraphSettings:
    cfg = config or {}
    env = _merged_env_values()
    return KnowledgeGraphSettings(
        enabled=_env_bool(REPORT_KG_ENABLED_ENV, False, cfg.get("report_kg_enabled"), env),
        uri=str(cfg.get("report_kg_neo4j_uri") or env.get(REPORT_KG_NEO4J_URI_ENV) or "bolt://localhost:7687"),
        username=str(cfg.get("report_kg_neo4j_username") or env.get(REPORT_KG_NEO4J_USERNAME_ENV) or "neo4j"),
        password=str(cfg.get("report_kg_neo4j_password") or env.get(REPORT_KG_NEO4J_PASSWORD_ENV) or ""),
        database=str(cfg.get("report_kg_neo4j_database") or env.get(REPORT_KG_NEO4J_DATABASE_ENV) or "neo4j"),
    )


class Neo4jKnowledgeGraphClient:
    def __init__(self, settings: KnowledgeGraphSettings) -> None:
        self.settings = settings
        self._driver: Any = None

    @property
    def driver(self) -> Any:
        if self._driver is None:
            try:
                from neo4j import GraphDatabase
            except ImportError as exc:
                raise RuntimeError("neo4j package is required when REPORT_KG_ENABLED=true") from exc
            self._driver = GraphDatabase.driver(
                self.settings.uri,
                auth=(self.settings.username, self.settings.password),
            )
        return self._driver

    def close(self) -> None:
        if self._driver is not None:
            self._driver.close()
            self._driver = None

    def verify_connectivity(self) -> None:
        self.driver.verify_connectivity()

    def execute_write(self, work: Any) -> Any:
        with self.driver.session(database=self.settings.database) as session:
            return session.execute_write(work)

    def execute_read(self, work: Any) -> Any:
        with self.driver.session(database=self.settings.database) as session:
            return session.execute_read(work)


def _env_bool(env_name: str, default: bool, explicit: Any = None, env: dict[str, str] | None = None) -> bool:
    raw = explicit if explicit is not None else (env or os.environ).get(env_name)
    if raw is None:
        return default
    return str(raw).strip().lower() in {"1", "true", "yes", "on"}


def _merged_env_values() -> dict[str, str]:
    values = dict(os.environ)
    dotenv_path = _find_project_dotenv()
    if dotenv_path is not None:
        for key, value in dotenv_values(dotenv_path).items():
            if value is not None and key not in values:
                values[key] = value
    return values


def _find_project_dotenv() -> Path | None:
    for base in (Path.cwd(), *Path.cwd().parents, Path(__file__).resolve(), *Path(__file__).resolve().parents):
        candidate = base / ".env" if base.is_dir() else base.parent / ".env"
        if candidate.is_file():
            return candidate
    return None
