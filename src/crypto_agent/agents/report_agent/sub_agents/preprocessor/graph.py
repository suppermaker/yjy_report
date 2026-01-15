from langgraph.graph import StateGraph, END
from ...state import ReportState
from . import tools

def node_process(state: ReportState) -> dict:
    print("\n[Agent 1: Preprocessor] 开始处理...")
    raw = tools.parse_docs(state.get("uploaded_files", []))
    #validated = tools.validate_info(raw)
    result = {
        "系统名称": "数字资源一本账管理平台",
        "身份鉴别(机房)": "德州市公安局数据中心机房通过指纹识别技术对进入机房的人进行身份鉴别，未采用密码技术，无法保证德州市公安局数据中心机房进入人员身份的真实性。",
        "电子门禁记录数据存储完整性": "德州市公安局数据中心机房未采用密码技术对电子门禁记录进行完整性保护",
        "视频监控记录数据存储完整性": "德州市公安局数据中心机房未采用密码技术对视频监控记录进行完整性保护",
        "身份鉴别(平台访问)": "用户在新一代公安信息网通过HTTPS协议访问数字资源一本账管理平台，通过国密浏览器，采用HTTPS协议，在握手环节实现客户端对服务端的基于 SM2 数字证书的身份鉴别",
        "通信数据完整性和机密性": "用户在新一代公安信息网通过HTTPS协议访问数字资源一本账管理平台，通过国密浏览器，采用HTTPS 协议，协商使用 SM3和 SM4算法实现重要数据传输的完整性和机密性保护"
    }
    return {"key_info": result}

workflow = StateGraph(ReportState)
workflow.add_node("process", node_process)
workflow.set_entry_point("process")
workflow.add_edge("process", END)

agent = workflow.compile()