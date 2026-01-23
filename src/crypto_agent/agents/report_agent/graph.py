from langgraph.graph import StateGraph, END
from .state import ReportState
from langgraph.checkpoint.memory import MemorySaver

# 导入所有子智能体的 CompiledGraph（子图）
from .sub_agents.preprocessor.graph import agent as preprocessor_agent
from .sub_agents.planner.graph import agent as planner_agent
from .sub_agents.writer.graph import agent as writer_agent
from .sub_agents.renderer.graph import agent as renderer_agent
from .sub_agents.auditor.graph import agent as auditor_agent


description = "密测报告生成专家。支持从文档解析、国标查阅到报告生成的全流程自动化服务。"
capabilities = {"research", "coding"}


# --- 路由逻辑---
def route_after_preprocess(state: ReportState) -> str:
    """预处理后的条件判断"""
    print("info_end-----", state.get("info_end"))
    if state.get("info_end", True):
        return "planner"
    return END


# --- 构建主图---
workflow = StateGraph(ReportState)
memory = MemorySaver()

# 1) 注册节点
workflow.add_node("preprocessor", preprocessor_agent)
workflow.add_node("planner", planner_agent)
workflow.add_node("writer", writer_agent)
workflow.add_node("renderer", renderer_agent)
workflow.add_node("auditor", auditor_agent)

# 2) 定义边
workflow.set_entry_point("preprocessor")

workflow.add_conditional_edges(
    "preprocessor",
    route_after_preprocess
)

workflow.add_edge("planner", "writer")
workflow.add_edge("writer", "renderer")
workflow.add_edge("renderer", "auditor")
workflow.add_edge("auditor", END)

# 3) 导出最终智能体
agent = workflow.compile(checkpointer=memory, name="Report Generation Expert")
