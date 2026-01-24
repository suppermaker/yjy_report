import logging
import os
from typing import Annotated, Optional
from typing import Annotated, Awaitable, Iterable, Literal, get_args, Callable
from pydantic import BaseModel, ConfigDict
from langchain_core.messages import AnyMessage
from langchain_core.prompts import ChatPromptTemplate, MessagesPlaceholder
from langchain_openai import ChatOpenAI
from langgraph.graph import add_messages
from pydantic import BaseModel, Field, create_model

from crypto_agent.types import AgentCapability, CryptoSubAgent
from crypto_agent.router.sub_agent_registry import SubAgentRegistry
from typing import List, Dict, Any, TypedDict, Annotated
logger = logging.getLogger(__name__)


class RouterState(BaseModel):

    model_config = ConfigDict(arbitrary_types_allowed=True)

    messages: Annotated[list[AnyMessage], add_messages]
    required_capability: AgentCapability | None = None
    route_target: str | None = None

    moderation_action: Literal["allow", "block"] | None = None
    moderation_label: str | None = None
    moderation_categories: tuple[str, ...] | None = None
    moderation_details: str | None = None
    moderation_message: str | None = None
    moderation_blocked_last_turn: bool = False
    moderation_block_count: int = 0

    # 各子Agent需要持久化维护的信息
    key_info: Optional[dict] = None
    file_list: Optional[list] = None
    file_content: Optional[list] = None
    file_vector_uri: Optional[list] = None
    # messages: Annotated[list[AnyMessage], add_messages]
    # required_capability: AgentCapability | None = None
    # route_target: str | None = None
    # moderation_action: Literal["allow", "block"] | None = None
    # moderation_label: str | None = None
    # moderation_categories: tuple[str, ...] | None = None
    # moderation_details: str | None = None
    # moderation_message: str | None = None
    # moderation_blocked_last_turn: bool = False
    # moderation_block_count: int = 0


capability_router_prompt_template = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            """你是一名子智能体能力判别器，负责判断用户请求是否需要代码生成能力。

工作流程：
- 通览对话历史，识别用户当前是否明确要求编写、生成、调试或修改代码。
- 若用户明确提出需要代码或程序，请返回 "coding"。
- 除上述情况（包括纯分析、调研、解释或无法确认）均返回 "research"。

注意：
- 不要提供任何解释，直接输出目标能力。
- 遇到模糊不清的需求时，使用 "research" 作为兜底。
""",
        ),
        MessagesPlaceholder(variable_name="conversation_history"),
    ]
)


domain_router_prompt_template = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            """你是一名领域路由器，负责在候选子智能体中挑选最贴切的目标，以处理用户的当前需求。

工作目标：
- 理解近期对话历史中用户的意图及涉及的密码学子领域或业务主题。
- 审阅候选子智能体的描述与能力说明，从 {agent_choices} 中筛选最契合的对象。
- 若不存在合适的候选，返回 "default" 作为兜底。

决策准则：
1. 只能在 {agent_choices} 中选取目标，禁止创造新名称。
2. 结合子智能体目录信息，判断其是否对应该问题的领域。
3. 当需求超出密码学主线、涉及翻译或系统细节探查等不在候选覆盖范围的内容，直接返回 "default"。
4. 无法确定或存在多重冲突时，优先回退到 "default"。

候选子智能体目录：
{sub_agent_info}

请直接输出目标子智能体名称，不要附加其他文本。
""",
        ),
        MessagesPlaceholder(variable_name="conversation_history"),
    ]
)

router_llm = ChatOpenAI(
    model="qwen3-max",
    temperature=0.0,
    api_key=os.getenv("QWEN_API_KEY"),
    base_url=os.getenv("QWEN_BASE_URL"),
)


def _format_sub_agent_catalog(sub_agents: Iterable[CryptoSubAgent]) -> str:
    formatted = []
    for agent in sub_agents:
        capabilities = ", ".join(sorted(agent.capabilities)) or "none"
        formatted.append(f"- {agent.name}: {agent.description} (能力: {capabilities})")
    return "\n".join(formatted) if formatted else "暂无已注册的子智能体。"


class CapabilityDecision(BaseModel):
    capability: Annotated[
        AgentCapability, Field(description="根据用户需求选择的目标能力")
    ]


def create_router_node(
    registry: SubAgentRegistry,
) -> Callable[[RouterState], Awaitable[dict[str, str]]]:
    assert "default" in registry, "The 'default' agent must be registered."
    assert registry["default"].capabilities == {"research", "coding"}, (
        "The 'default' agent must have both 'research' and 'coding' capabilities."
    )

    async def router_node(state: RouterState) -> dict[str, str]:
        capability_router_chain = (
            capability_router_prompt_template
            | router_llm.with_structured_output(
                CapabilityDecision, method="function_calling"
            )
        ).with_config({"run_name": "Capability Router"})

        capability_decision = await capability_router_chain.ainvoke(
            {"conversation_history": state.messages}
        )

        if capability_decision.capability not in get_args(AgentCapability):
            logger.warning(
                f"Invalid capability '{capability_decision.capability}' returned. "
                "Defaulting to 'research'."
            )
            capability_decision.capability = "research"

        qualified_agents = [
            agent
            for agent in registry.values()
            if capability_decision.capability in agent.capabilities
        ]

        assert qualified_agents, (
            "`At least `default` agent should be available, "
            f"but no agents found for capability '{capability_decision.capability}'."
            " There are errors in code logic."
        )

        agent_choices = [agent.name for agent in qualified_agents]

        RouterDecision = create_model(
            "RouterDecision",
            target=(Literal[*agent_choices], Field(description="目标子智能体名称")),
        )

        domain_router_chain = (
            domain_router_prompt_template
            | router_llm.with_structured_output(
                RouterDecision, method="function_calling"
            )
        ).with_config({"run_name": "Domain Router"})

        domain_decision = await domain_router_chain.ainvoke(
            {
                "conversation_history": state.messages,
                "agent_choices": ", ".join(agent_choices),
                "sub_agent_info": _format_sub_agent_catalog(qualified_agents),
            }
        )

        if domain_decision.target not in agent_choices:
            logger.warning(
                f"Invalid target '{domain_decision.target}' returned. "
                "Defaulting to 'default'."
            )
            domain_decision.target = "default"

        return {
            "required_capability": capability_decision.capability,
            "route_target": domain_decision.target,
        }

    async def exception_guarded_router_node(
        state: RouterState,
    ) -> dict[str, str]:
        try:
            return await router_node(state)
        except Exception as e:
            logger.error(
                f"Router node encountered an error: {e}, falling back to default."
            )
            return {
                "required_capability": "research",
                "route_target": "default",
            }

    return exception_guarded_router_node
