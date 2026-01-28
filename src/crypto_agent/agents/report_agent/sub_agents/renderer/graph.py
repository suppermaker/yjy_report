import os
import datetime
import zipfile
import traceback
import re
import base64  # 新增
import io      # 新增
from pathlib import Path
import copy
import json
# 新增 Mm 用于指定图片宽度，InlineImage 用于构建图片对象
from docx.shared import Mm 
from docxtpl import DocxTemplate, InlineImage 
import jinja2
from langchain_core.messages import AIMessage
from langgraph.graph import StateGraph, END
from crypto_agent.agents.report_agent.state import ReportState
from jinja2.exceptions import TemplateSyntaxError 
from langchain_core.runnables import RunnableConfig
from crypto_agent.agents.report_agent.sub_agents.renderer.tools import get_mock_context, process_images_in_context, pre_process_data
from crypto_agent.agents.report_agent.sub_agents.renderer.tools import get_session_img_path, merge_up_one_layer
from dotenv import load_dotenv

load_dotenv()

reports_dir_str = os.getenv(
    "REPORTS_DIR",
    "./output_reports"
)



def node_render(state: ReportState, config: RunnableConfig) -> dict:
    """
    渲染节点：
    1. 读取 state["generated_content"] 作为数据源
    2. 自动识别并转换 Base64 图片
    3. 生成 Word 文档
    """
    print("\n[Agent 4: Renderer] 开始渲染文档...")

    # -------------------------------------------------------
    # 1. 准备模板路径
    # -------------------------------------------------------
    template_path_str = state.get("template_file")
    if not template_path_str:
        base_dir = Path(__file__).parent
        template_path = base_dir / "templates" / "report_template_no_system_info.docx"
    else:
        template_path = Path(template_path_str)

    if not template_path.exists():
        return {"messages": [AIMessage(content=f"❌ 错误: 找不到模板文件: {template_path}")]}

    # 2. 准备数据对象 DocxTemplate (提前初始化)
    doc = DocxTemplate(template_path)

    render_context = {}
    render_context.update(get_mock_context())
    # -------------------------------------------------------
    # 3. 获取 thread_id 并加载图片数据，处理 Base64 图片
    # -------------------------------------------------------
    # thread_id = config.get("configurable", {}).get("thread_id", "default_user")
    # image_json_path = get_session_file_path(thread_id)

    thread_id = config.get("configurable", {}).get("thread_id", "default_user")
    image_json_path = Path(get_session_img_path(thread_id))
    saved_images_data = {}
    if image_json_path.exists():
        try:
            with open(image_json_path, "r", encoding="utf-8") as f:
                saved_images_data = json.load(f)
                for k, v in saved_images_data.items():
                    render_context[k] = v
            print(f"📸 已加载图片数据: {image_json_path}")
        except Exception as e:
            print(f"⚠️ 图片数据加载失败: {e}")
    else:
        print(f"⚠️ 未找到图片数据文件: {image_json_path}")

    try:
        print("DEBUG:正在处理上下文中的 Base64 图片...")
        process_images_in_context(doc, render_context)
    except Exception as e:
        print(f"⚠️ 图片预处理过程出现非致命错误: {e}")


    # 4. 读取生成的变量文件
    # (假设变量文件路径为 state["generated_content_path"]，并读取其中的内容)
    generated_content_path = Path(state.get("generated_data_path"))
    if generated_content_path.exists():
        try:
            with open(generated_content_path, "r", encoding="utf-8") as f:
                generated_variables = json.load(f)
                generated_variables = merge_up_one_layer(generated_variables)
                render_context.update(generated_variables)
            print(f"📸 已加载变量文件: {generated_content_path}")
        except Exception as e:
            print(f"⚠️ 变量文件加载失败: {e}")

    render_context = pre_process_data(render_context)
    # -------------------------------------------------------
    # 5. 配置输出路径
    # -------------------------------------------------------
    output_base_dir = Path(reports_dir_str)
    web_url_prefix = "/static/reports"

    try:
        if not output_base_dir.exists():
            output_base_dir.mkdir(parents=True, exist_ok=True)
    except (PermissionError, OSError):
        output_base_dir = Path("./output_reports")
        output_base_dir.mkdir(parents=True, exist_ok=True)
        web_url_prefix = f"file://{output_base_dir.absolute()}"

    timestamp = datetime.datetime.now().strftime('%Y%m%d_%H%M%S')
    filename = f"Phy_Sec_Report_{timestamp}.docx"
    output_path = output_base_dir / filename
    download_link = f"{web_url_prefix}/{filename}"

    # -------------------------------------------------------
    # 5. 执行渲染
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
        # 此时 render_context 中的 'img' 已经是对象了，可以直接渲染
        doc.render(render_context)


        doc.save(output_path)
        print(f"✅ 报告保存成功: {output_path}")

        success_msg = (
            f"✅ **报告生成完毕**\n\n"
            f"📄 **文件名**: `{filename}`\n"
            f"🔗 [点击此处下载报告]({download_link})"
        )

        return {
            "report_draft_path": str(output_path),
            "messages": [AIMessage(content=success_msg)]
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
workflow.add_node("rendering", node_render)
workflow.set_entry_point("rendering")
workflow.add_edge("rendering", END)
agent = workflow.compile()