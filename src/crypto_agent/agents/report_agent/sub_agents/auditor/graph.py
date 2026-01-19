# crypto_agent/agents/report_agent/sub_agents/auditor/graph.py

from langgraph.graph import StateGraph, END
from langchain_core.messages import AIMessage
from ...state import ReportState
from . import tools
import os

def node_audit(state: ReportState) -> dict:
    """
    审核节点：调用工具检查生成的报告，并生成最终反馈
    """
    print("\n[Agent 5: Auditor] 开始质检...")
    
    draft_path = state.get("report_draft_path")
    key_info = state.get("key_info", {})
    
    # 如果没有生成路径，直接报错
    if not draft_path:
        return {
            "messages": [AIMessage(content="❌ 审核失败：未找到生成的报告路径。")]
        }

    # --- 执行检查工具 ---
    integrity_res = tools.integrity_check(draft_path)
    consistency_res = tools.consistency_check(draft_path, key_info)
    
    # --- 构造最终消息 ---
    # 提取文件名用于显示
    file_name = os.path.basename(draft_path)
    # 假设 web 路径映射 (需与 renderer 保持一致或从 state 获取)
    web_url = f"/static/reports/{file_name}" 
    
    msg_lines = []
    audit_passed = integrity_res["passed"] and consistency_res["passed"]

    if audit_passed:
        msg_lines.append(f"🎉 **报告生成与审核通过**")
        msg_lines.append(f"✅ **完整性检查**: 通过 (无未渲染标签)")
        msg_lines.append(f"✅ **一致性检查**: 通过 (关键信息匹配)")
    else:
        msg_lines.append(f"⚠️ **报告生成完毕，但存在质量风险**")
        
        # 输出完整性问题
        if not integrity_res["passed"]:
            msg_lines.append(f"❌ **完整性问题**:")
            for issue in integrity_res["issues"]:
                msg_lines.append(f"  - {issue}")
        else:
            msg_lines.append(f"✅ **完整性检查**: 通过")

        # 输出一致性问题
        if not consistency_res["passed"]:
            msg_lines.append(f"❌ **一致性问题**:")
            for issue in consistency_res["issues"]:
                msg_lines.append(f"  - {issue}")
        else:
            msg_lines.append(f"✅ **一致性检查**: 通过")

    msg_lines.append(f"\n📥 [点击下载最终报告]({web_url})")
    
    final_message = "\n".join(msg_lines)

    # 此时 draft 实际上就是 final (除非你有专门的重命名/归档逻辑)
    # 如果通过审核，可以考虑复制一份到 final 目录，这里简化处理直接使用
    return {
        "final_report_path": draft_path,
        "final_message": final_message,
        "messages": [AIMessage(content=final_message)]
    }

# --- 构建图 ---
workflow = StateGraph(ReportState)
workflow.add_node("auditing", node_audit)
workflow.set_entry_point("auditing")
workflow.add_edge("auditing", END)

agent = workflow.compile()