from __future__ import annotations

import asyncio

from langchain_core.messages import HumanMessage

from crypto_agent_domain.report.workflows.report_lifecycle.lifecycle import IntentKind
from crypto_agent_domain.report.workflows.report_lifecycle.nodes.session_nodes import parse_intent_node


def test_parse_intent_falls_back_to_manage_materials_for_reference_source() -> None:
    async def run() -> None:
        result = await parse_intent_node(
            {
                "messages": [HumanMessage(content="1、密测过程信息.docx\n检索到 1 个引用来源")],
                "orchestrator_lifecycle": True,
            },
            {"configurable": {}},
        )

        assert result["user_intent"].intent == IntentKind.MANAGE_MATERIALS

    asyncio.run(run())
