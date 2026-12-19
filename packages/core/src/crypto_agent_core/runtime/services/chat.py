from dataclasses import dataclass
import json
from typing import Any, AsyncGenerator, Dict, List

from langgraph.errors import GraphInterrupt
from langgraph.types import Command

from crypto_agent_core import agent
from crypto_agent_core.runtime.registry.registry import get_agent_registry
from crypto_agent_core.tools.nodes import user_friendly_output_node


@dataclass
class StreamEvent:
    """通用流事件，与传输协议无关"""

    type: str  # "content", "thinking_start", "thinking_end", "error", "done"
    data: str = ""
    run_id: str = ""
    metadata: Dict[str, Any] = None


class AgentChatService:
    """Agent 聊天业务逻辑服务"""

    def __init__(self):
        self._agent_cache = {}

    def convert_messages(self, openai_messages: List[Dict]) -> List[Dict]:
        """将 OpenAI 格式消息转换为 Agent 内部格式"""
        return [
            {"role": msg.get("role"), "content": msg.get("content")}
            for msg in openai_messages
        ]

    def _get_or_create_agent(self, model: str, chat_id: str):
        agent_registry = get_agent_registry()
        """获取或创建 Agent 实例（可加入缓存逻辑）"""
        if model == "玄知大模型":
            return agent.create_main_agent()
        elif model in agent_registry.keys():
            return agent.create_agent_by_name(model)
        return agent.create_default_agent()

    def _is_internal_tool_stream_chunk(self, chunk: Any) -> bool:
        if getattr(chunk, "tool_call_chunks", None) or getattr(chunk, "tool_calls", None):
            return True

        content = getattr(chunk, "content", None)
        if not isinstance(content, str) or not content.strip():
            return False
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError:
            return False
        if not isinstance(parsed, list):
            return False
        return all(
            isinstance(item, dict)
            and isinstance(item.get("name"), str)
            and item["name"].startswith("route_to_")
            for item in parsed
        )

    async def stream_chat(
        self, messages: List[Dict], model: str, chat_id: str, user_id: str
    ) -> AsyncGenerator[StreamEvent, None]:
        """
        处理流式聊天，产生通用事件流
        不处理 SSE 格式，只关注业务语义
        """
        agent_instance = self._get_or_create_agent(model, chat_id)

        # 处理中断恢复逻辑
        prev_state = agent_instance.get_state({"configurable": {"thread_id": chat_id, "user_id": user_id}})

        if prev_state.interrupts:
            agent_input = Command(resume=messages[-1]["content"])
        else:
            agent_input = {"messages": messages}

        thinking_flag = False
        emitted_content = False

        async for event in agent_instance.astream_events(
            input=agent_input,
            config={"recursion_limit": 80, "configurable": {"thread_id": chat_id, "user_id": user_id}},
        ):
            run_id = event.get("run_id", "")

            # 处理工具错误
            if event["event"] == "on_tool_error":
                error = event["data"].get("error", "工具执行出错")
                if isinstance(error, GraphInterrupt):
                    error_msg = error.args[0][0].value
                else:
                    error_msg = str(error)
                yield StreamEvent(type="error", data=f"\n{error_msg}\n", run_id=run_id)
                continue

            # 处理思考标记
            if event["event"] == "on_custom_event":
                if event["name"] == "thinking::beginning":
                    thinking_flag = True
                    yield StreamEvent(type="thinking_start", run_id=run_id)
                elif event["name"] == "thinking::ending":
                    thinking_flag = False
                    yield StreamEvent(type="thinking_end", run_id=run_id)
                elif event["name"] == "content::custom":
                    chunk = event["data"].get("chunk", "")
                    emitted_content = True
                    yield StreamEvent(type="content", data=chunk.content, run_id=run_id)
                continue

            # 处理模型流式输出
            if event["event"] == "on_chat_model_stream":
                chunk = event["data"].get("chunk")
                tags = event.get("tags", [])

                # 跳过内部进度标记且处于思考状态的情况
                if "internal::progress" in tags and thinking_flag:
                    continue
                if self._is_internal_tool_stream_chunk(chunk):
                    continue

                if chunk and hasattr(chunk, "content"):
                    content = chunk.content
                    if content:
                        emitted_content = True
                        yield StreamEvent(type="content", data=content, run_id=run_id)
                continue

            # 处理模型结束后的友好输出
            if event["event"] == "on_chat_model_end":
                if "internal::progress" in event.get("tags", []) and thinking_flag:
                    async for chunk in user_friendly_output_node(
                        event["data"].get("output")
                    ):
                        emitted_content = True
                        yield StreamEvent(
                            type="content", data=chunk.content, run_id=run_id
                        )
                continue

            if event["event"] == "on_chain_end" and event.get("name") == "Report Generation Expert":
                if emitted_content:
                    continue
                output = event.get("data", {}).get("output")
                messages = output.get("messages") if isinstance(output, dict) else None
                if messages:
                    content = getattr(messages[-1], "content", "")
                    if isinstance(content, str) and content:
                        emitted_content = True
                        yield StreamEvent(type="content", data=content, run_id=run_id)
                continue

            # 处理工具结束（待办事项特殊逻辑）
            if event["event"] == "on_tool_end":
                if event["name"] == "write_todos":
                    todo_list = event["data"].get("output", {}).update.get("todos", [])

                    for i, item in enumerate(todo_list):
                        status = item.get("status", "pending")

                        if status == "completed":
                            continue
                        elif status == "in_progress":
                            if i == 0 and not thinking_flag:
                                thinking_flag = True
                                yield StreamEvent(type="thinking_start", run_id=run_id)

                            content = f"\n### {item.get('content', '')}\n"
                            yield StreamEvent(
                                type="content", data=content, run_id=run_id
                            )
                            break  # 只显示第一个进行中的任务
                        else:
                            continue
                    else:
                        if thinking_flag:
                            thinking_flag = False
                            yield StreamEvent(type="thinking_end", run_id=run_id)

        yield StreamEvent(type="done", run_id=run_id)

    def get_available_models(self) -> List[Dict[str, str]]:
        """返回可用模型列表"""
        agent_registry = get_agent_registry()
        models = [{"id": "玄知大模型", "description": "主模型"}]

        # 从 registry 获取其他模型
        for model_name in agent_registry.keys():
            models.append({"id": model_name, "description": ""})

        return models


chat_service = AgentChatService()
