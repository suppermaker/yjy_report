import os
import datetime
import zipfile
import traceback
import re
from pathlib import Path
from docxtpl import DocxTemplate
from langchain_core.messages import AIMessage
# 1. 导入 LangGraph 组件
from langgraph.graph import StateGraph, END
from crypto_agent.agents.report_agent.state import ReportState
from jinja2.exceptions import TemplateSyntaxError 


def node_render(state: ReportState) -> dict:
    """
    渲染节点：
    1. 读取 state["generated_content"] 作为数据源
    2. 读取 state["template_file"] 作为模板路径
    3. 生成 Word 文档并保存到指定目录
    4. 更新 state["report_draft_path"] 和 state["messages"]
    """
    print("\n[Agent 4: Renderer] 开始渲染文档...")

    # -------------------------------------------------------
    # 1. 准备数据与模板
    # -------------------------------------------------------
    render_context = state.get("generated_content", {})
    
    # 简单的空数据检查
    if not render_context:
        print("⚠️ 警告: generated_content 为空，生成的报告可能没有内容。")

    # 获取模板路径
    template_path_str = state.get("template_file")
    
    # 如果 State 中没指定模板，使用默认路径
    if not template_path_str:
        base_dir = Path(__file__).parent
        template_path = base_dir / "templates" / "report_template.docx"
        print(f"ℹ️ State 中未指定模板，使用默认路径: {template_path}")
    else:
        template_path = Path(template_path_str)

    if not template_path.exists():
        error_msg = f"❌ 错误: 找不到模板文件: {template_path}"
        print(error_msg)
        return {
            "messages": [AIMessage(content=error_msg)]
        }

    # -------------------------------------------------------
    # 2. 配置输出路径 (服务器/本地 兼容模式)
    # -------------------------------------------------------
    # 目标服务器路径
    output_base_dir = Path("/home/xidian/open-webui-data/open-webui-static/reports")
    
    # Web 下载链接前缀
    web_url_prefix = "/static/reports"

    # 检查输出目录是否存在，不存在则创建；如果无权限则回退到本地临时目录
    try:
        if not output_base_dir.exists():
            output_base_dir.mkdir(parents=True, exist_ok=True)
    except (PermissionError, OSError):
        # 回退逻辑：使用当前目录下的 output
        output_base_dir = Path("./output_reports")
        output_base_dir.mkdir(parents=True, exist_ok=True)
        print(f"⚠️ 服务器路径无法访问，已切换输出目录至本地: {output_base_dir}")
        # 注意：路径变了，Web 下载链接可能失效，这里仅提示
        web_url_prefix = f"file://{output_base_dir.absolute()}"

    # 生成文件名
    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"Phy_Sec_Report_{timestamp}.docx"
    output_path = output_base_dir / filename
    download_link = f"{web_url_prefix}/{filename}"

    # -------------------------------------------------------
    # 3. 执行渲染与 XML 检查
    # -------------------------------------------------------
    try:
        print(f"DEBUG: 使用模板: {template_path}")
        print(f"DEBUG: 渲染数据 Keys: {list(render_context.keys())}")

        # --- [Debug] XML 标签完整性检查 ---
        # 防止 Word 自动格式化把 {{ key }} 或 {% for %} 切碎
        try:
            with zipfile.ZipFile(template_path, 'r') as z:
                xml_content = z.read('word/document.xml').decode('utf-8')
                
                # 简单检查数据中的第一个 Key 是否存在于 XML 中
                if render_context:
                    for i in range(len(render_context)):
                        pass  # Placeholder for future logic
                        first_key = list(render_context.keys())[i]
                        # 也可以指定检查特定的复杂标签，如 "table_1.rooms"
                        check_target = first_key 
                    
                        if check_target in xml_content:
                            print(f"✅ XML 预检通过: 发现标签 '{check_target}'")
                        else:
                            print(f"⚠️ XML 预检警告: 未在模板 XML 中找到 '{check_target}'。")
                            print("   -> 可能是 Word 将标签切分了 (例如: { { key } })，渲染可能会失败或不显示。")
                        
                            # 尝试打印 'for' 循环附近的上下文帮助排查
                            matches = re.findall(r'.{0,20}for.{0,50}', xml_content)
                            if matches:
                                print(f"   XML片段示例: ...{matches}...")
        except Exception as e_xml:
            print(f"⚠️ XML 检查跳过: {e_xml}")
        # ----------------------------------

        # 加载模板并渲染
        doc = DocxTemplate(template_path)
        
        # 核心渲染步骤
        doc.render(render_context)
        
        # 保存
        doc.save(output_path)
        print(f"✅ 报告保存成功: {output_path}")

        # 构造成功消息
        success_msg = (
            f"✅ **报告生成完毕**\n\n"
            f"📄 **文件名**: `{filename}`\n"
            f"🔗 [点击此处下载报告]({download_link})"
        )

        # -------------------------------------------------------
        # 4. 返回状态更新
        # -------------------------------------------------------
        return {
            "report_draft_path": str(output_path),  # 更新 draft 路径
            "messages": [AIMessage(content=success_msg)] # 追加回复
        }

    except Exception as e:
        # 🔴 修复 1: 定义 error_msg，否则这里会报 UnboundLocalError
        error_info = str(e) # 获取错误信息的字符串表示
        error_msg = f"❌ [严重错误] 报告渲染失败\n错误信息: {error_info}"
        
        print(f"\n❌ [捕获异常] {type(e).__name__}")
        
        # 🔴 修复 2: 安全地访问 lineno (只有 TemplateSyntaxError 才有 lineno)
        if isinstance(e, TemplateSyntaxError):
            print(f"👉 Jinja2 语法错误行号: {e.lineno}")
            error_msg += f"\nXML 报错行号: {e.lineno}"
            error_msg += "\n(提示: 请检查 Word 模板中是否有拼写检查分割了标签，如 '{ %' 或 '% }')"
        
        # 打印完整堆栈方便调试
        traceback.print_exc()

        # 返回包含错误信息的 AIMessage
        return {"messages": [AIMessage(content=error_msg)]}

workflow = StateGraph(ReportState)

# 添加节点：名称必须与主图(Report Agent)中调用的名称对应，
# 但这里作为子图，节点名通常不影响外部，除非有复杂路由
workflow.add_node("rendering", node_render)

# 设置入口点：一进来就运行 rendering
workflow.set_entry_point("rendering")

# 设置出口：运行完 rendering 就结束
workflow.add_edge("rendering", END)

# 编译图，并赋值给 agent 变量
# 【重要】外部文件 import agent 就是 import 这个变量
agent = workflow.compile()