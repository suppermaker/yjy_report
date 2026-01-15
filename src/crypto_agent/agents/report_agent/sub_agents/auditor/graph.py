from langgraph.graph import StateGraph, END
from langchain_core.messages import AIMessage
from ...state import ReportState
from . import tools

def node_audit(state: ReportState) -> dict:
    print("\n[Agent 5: Auditor] 开始质检...")
    check1 = tools.consistency_check(state["report_draft_path"])
    check2 = tools.integrity_check(state["report_draft_path"])
    
    final_path = state["report_draft_path"].replace("draft", "final")
    msg = f"报告生成完毕！\n下载地址"
    
    # 必须返回 messages 以便前端显示
    return {
        "final_report_path": final_path,
        "final_message": msg,
        "messages": [AIMessage(content=msg)]
    }

workflow = StateGraph(ReportState)
workflow.add_node("auditing", node_audit)
workflow.set_entry_point("auditing")
workflow.add_edge("auditing", END)

agent = workflow.compile()