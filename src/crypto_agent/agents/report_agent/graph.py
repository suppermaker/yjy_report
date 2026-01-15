from langgraph.graph import StateGraph, END
from langchain_core.messages import AIMessage
from .state import ReportState

# 导入所有子智能体的 CompiledGraph
from .sub_agents.preprocessor.graph import agent as preprocessor_agent
from .sub_agents.planner.graph import agent as planner_agent
from .sub_agents.writer.graph import agent as writer_agent
from .sub_agents.renderer.graph import agent as renderer_agent
from .sub_agents.auditor.graph import agent as auditor_agent

# 元数据配置 (供系统 Router 扫描)
description = "密测报告生成专家。支持从文档解析、国标查阅到报告生成的全流程自动化服务。"
capabilities = {"research"}

# --- 节点封装函数 ---

def call_preprocessor(state: ReportState) -> dict:
    return preprocessor_agent.invoke(state)

def call_planner(state: ReportState) -> dict:
    return planner_agent.invoke(state)

def call_writer(state: ReportState) -> dict:
    return writer_agent.invoke(state)

def call_renderer(state: ReportState) -> dict:
    return renderer_agent.invoke(state)

def call_auditor(state: ReportState) -> dict:
    return auditor_agent.invoke(state)

def ask_user_node(state: ReportState) -> dict:
    """当信息缺失时的交互节点"""
    print("\n[Orchestrator] 信息缺失，中断流程...")
    missing = state["key_info"].get("missing_fields", [])
    msg = f"无法继续生成。缺少关键信息: {missing}。请补充上传相关文档。"
    return {
        "messages": [AIMessage(content=msg)]
    }

# --- 路由逻辑 ---
def route_after_preprocess(state: ReportState) -> str:
    """预处理后的条件判断"""
    # 如果信息完整 -> 进入规划
    print("info_end-----", state.get("info_end"))
    if state.get("info_end", True):
        return "planner"
    # 否则 -> 询问用户
    return "ask_user"

# --- 构建主图 ---
workflow = StateGraph(ReportState)

# 1. 注册节点
workflow.add_node("preprocessor", call_preprocessor)
workflow.add_node("planner", call_planner)
workflow.add_node("writer", call_writer)
workflow.add_node("renderer", call_renderer)
workflow.add_node("auditor", call_auditor)
workflow.add_node("ask_user", ask_user_node)

# 2. 定义边
workflow.set_entry_point("preprocessor")

# 条件分支
workflow.add_conditional_edges(
    "preprocessor",
    route_after_preprocess,
    {
        "planner": "planner",
        "ask_user": "ask_user"
    }
)

# 顺序执行流
workflow.add_edge("planner", "writer")
workflow.add_edge("writer", "renderer")
workflow.add_edge("renderer", "auditor")
workflow.add_edge("auditor", END)
workflow.add_edge("ask_user", END)

# 3. 导出最终智能体
agent = workflow.compile()