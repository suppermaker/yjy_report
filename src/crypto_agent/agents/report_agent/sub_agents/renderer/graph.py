from langgraph.graph import StateGraph, END
from ...state import ReportState
from . import tools

def node_render(state: ReportState) -> dict:
    print("\n[Agent 4: Renderer] 开始渲染文档...")
    path = tools.render_docx(state["generated_content"], state.get("template_file"))
    return {"report_draft_path": path}

workflow = StateGraph(ReportState)
workflow.add_node("rendering", node_render)
workflow.set_entry_point("rendering")
workflow.add_edge("rendering", END)

agent = workflow.compile()