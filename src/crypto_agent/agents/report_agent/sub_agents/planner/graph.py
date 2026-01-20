from langgraph.graph import StateGraph, END
from ...state import ReportState
from . import tools

def node_plan(state: ReportState) -> dict:
    print("\n[Agent 2: Planner] 启动... 正在规划报告结构")
    
    # 调用工具生成计划 
    plan = tools.generate_full_report_plan()
    
    print(f"规划完成，共 {len(plan)} 个章节待生成。")
    # 打印前3个和后3个看看
    # if len(plan) > 6:
    #     preview = [p['id'] for p in plan[:3]] + ["..."] + [p['id'] for p in plan[-3:]]
    #     print(f"      示例: {preview}")
    print(f"plan:{plan}")
    # 更新全局状态
    return {"report_plan": plan}

workflow = StateGraph(ReportState)
workflow.add_node("planning", node_plan)
workflow.set_entry_point("planning")
workflow.add_edge("planning", END)

agent = workflow.compile()