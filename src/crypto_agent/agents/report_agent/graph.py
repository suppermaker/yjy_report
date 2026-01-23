from langgraph.graph import StateGraph, END
from langchain_core.messages import AIMessage
from .state import ReportState
from langgraph.checkpoint.memory import MemorySaver
# 导入所有子智能体的 CompiledGraph
from .sub_agents.preprocessor.graph import agent as preprocessor_agent
from .sub_agents.planner.graph import agent as planner_agent
from .sub_agents.writer.graph import agent as writer_agent
from .sub_agents.renderer.graph import agent as renderer_agent
from .sub_agents.auditor.graph import agent as auditor_agent

# 元数据配置 (供系统 Router 扫描)
description = "密测报告生成专家。支持从文档解析、国标查阅到报告生成的全流程自动化服务。"
capabilities = {"research", "coding"}

# --- 节点封装函数 ---

async def call_preprocessor(state: ReportState) -> dict:
    return await preprocessor_agent.ainvoke(state)

def call_planner(state: ReportState) -> dict:
    return planner_agent.invoke(state)

def call_writer(state: ReportState) -> dict:
    return writer_agent.invoke(state)

def call_renderer(state: ReportState) -> dict:
    return renderer_agent.invoke(state)

def call_auditor(state: ReportState) -> dict:
    return auditor_agent.invoke(state)



# --- 路由逻辑 ---
def route_after_preprocess(state: ReportState) -> str:
    """预处理后的条件判断"""
    # 如果信息完整 -> 进入规划
    print("info_end-----", state.get("info_end"))
    if state.get("info_end", True):
        return "planner"
    # 否则 -> 询问用户
    return END

# --- 构建主图 ---
workflow = StateGraph(ReportState)
memory = MemorySaver()
# 1. 注册节点
workflow.add_node("preprocessor", call_preprocessor)
workflow.add_node("planner", call_planner)
workflow.add_node("writer", call_writer)
workflow.add_node("renderer", call_renderer)
workflow.add_node("auditor", call_auditor)

# 2. 定义边
workflow.set_entry_point("preprocessor")

# 条件分支
workflow.add_conditional_edges(
    "preprocessor",
    route_after_preprocess
)

# 顺序执行流
workflow.add_edge("planner", "writer")
workflow.add_edge("writer", "renderer")
workflow.add_edge("renderer", "auditor")
workflow.add_edge("auditor", END)

# 3. 导出最终智能体
agent = workflow.compile(checkpointer=memory, name="Report Generation Expert")