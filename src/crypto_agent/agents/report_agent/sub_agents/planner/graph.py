from langgraph.graph import StateGraph, END
from ...state import ReportState
from . import tools

def node_plan(state: ReportState) -> dict:
    print("\n[Agent 2: Planner] 生成执行计划...")
    
    # 获取 Config 中的静态计划
    plan = tools.get_report_plan()
    
    print(f"计划加载完成: 共 {len(plan)} 个章节待生成。")
    print(plan)
    return {"report_plan": plan}

workflow = StateGraph(ReportState)
workflow.add_node("planning", node_plan)
workflow.set_entry_point("planning")
workflow.add_edge("planning", END)
agent = workflow.compile()