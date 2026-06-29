from __future__ import annotations

from typing import Any

from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig

from ..context import ReportState
from ..lifecycle import IntentKind, UserIntent
from ..runtime_config import _build_lifecycle_store, _configurable, _lifecycle_runtime_config, _require_config_value
from ..routing import _plain_orchestrator_lifecycle_intent
from ..services import has_report_material_source
from .base import _emit_content

async def load_session_node(state: ReportState, config: RunnableConfig) -> dict[str, Any]:
    runtime_config = _lifecycle_runtime_config(state, config)
    try:
        store = _build_lifecycle_store(runtime_config)
        thread_id = _require_config_value(runtime_config, "thread_id")
        user_id = _require_config_value(runtime_config, "user_id")
        session = await store.load_session(thread_id, user_id)
        return {
            "thread_id": thread_id,
            "owner_user_id": user_id,
            "report_session": session,
            "active_report_id": session.active_report_id or "",
            "active_version_id": session.active_version_id or "",
            "report_generated": bool(session.active_report_id and session.active_version_id),
        }
    except Exception as exc:
        message = "报告生成未完成：会话初始化失败，请确认请求 metadata 中包含有效的 chat_id 和 user_id。"
        await _emit_content(message, config)
        return {
            "lifecycle_status": "failed",
            "lifecycle_error": {"error_class": type(exc).__name__, "gate": "load_session"},
            "messages": [AIMessage(content=message)],
        }


async def parse_intent_node(state: ReportState, config: RunnableConfig) -> dict[str, Any]:
    runtime_config = _lifecycle_runtime_config(state, config)
    try:
        raw_intent = (
            _configurable(runtime_config).get("intent_kind")
            or state.get("intent_kind")
            or _plain_orchestrator_lifecycle_intent(state)
        )
        if raw_intent is None and has_report_material_source(dict(state)):
            raw_intent = "manage_materials"
        if raw_intent is None:
            raise ValueError("intent_kind is required for lifecycle orchestrator.")
        intent = UserIntent(
            intent=IntentKind(str(raw_intent)),
            confidence_score=1.0,
            confidence_reason="explicit lifecycle intent",
            question=state.get("question"),
            target_sections=list(state.get("target_sections") or []),
        )
        return {"user_intent": intent}
    except Exception as exc:
        message = "报告生成未完成：没有获得明确的报告生命周期意图。"
        await _emit_content(message, config)
        return {
            "lifecycle_status": "failed",
            "lifecycle_error": {"error_class": type(exc).__name__, "gate": "intent"},
            "messages": [AIMessage(content=message)],
        }
