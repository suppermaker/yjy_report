import os
import datetime
import zipfile
import traceback
import re
import base64  # 新增
import io      # 新增
from pathlib import Path

# 新增 Mm 用于指定图片宽度，InlineImage 用于构建图片对象
from docx.shared import Mm 
from docxtpl import DocxTemplate, InlineImage 

from langchain_core.messages import AIMessage
from langgraph.graph import StateGraph, END
from crypto_agent.agents.report_agent.state import ReportState
from jinja2.exceptions import TemplateSyntaxError 


def process_images_in_context(doc, context):
    """
    递归遍历 context 字典/列表，查找键名为 'img' 且值为 Base64 字符串的数据，
    将其转换为 InlineImage 对象。
    """
    if isinstance(context, dict):
        for key, value in context.items():
            # 如果 key 是 'img' 且是字符串，尝试转换
            if key == 'img' and isinstance(value, str) and value.strip():
                try:
                    # 1. 处理 Base64 前缀 (如 data:image/png;base64,...)
                    if "base64," in value:
                        base64_data = value.split("base64,")[1]
                    else:
                        base64_data = value
                    
                    # 2. 解码图片
                    image_data = base64.b64decode(base64_data)
                    image_stream = io.BytesIO(image_data)
                    
                    # 3. 创建 InlineImage 对象
                    # width=Mm(140) 大约适配 A4 纸默认页边距的宽度，可根据需要调整
                    img_obj = InlineImage(doc, image_stream, width=Mm(140))
                    
                    # 4. 原地替换
                    context[key] = img_obj
                    # print(f"DEBUG: 成功转换图片 key: {key}")
                except Exception as e:
                    print(f"⚠️ 图片转换失败 (key={key}): {e}")
            
            # 递归处理嵌套字典或列表
            elif isinstance(value, (dict, list)):
                process_images_in_context(doc, value)
                
    elif isinstance(context, list):
        for item in context:
            process_images_in_context(doc, item)

def node_render(state: ReportState) -> dict:
    """
    渲染节点：
    1. 读取 state["generated_content"] 作为数据源
    2. 自动识别并转换 Base64 图片
    3. 生成 Word 文档
    """
    print("\n[Agent 4: Renderer] 开始渲染文档...")

    # -------------------------------------------------------
    # 1. 准备路径
    # -------------------------------------------------------
    template_path_str = state.get("template_file")
    if not template_path_str:
        base_dir = Path(__file__).parent
        template_path = base_dir / "templates" / "report_template.docx"
    else:
        template_path = Path(template_path_str)

    if not template_path.exists():
        return {"messages": [AIMessage(content=f"❌ 错误: 找不到模板文件: {template_path}")]}

    # -------------------------------------------------------
    # 2. 准备数据对象 DocxTemplate (提前初始化)
    # -------------------------------------------------------
    # 【重要】必须先创建 doc 对象，因为 InlineImage 需要它作为参数
    try:
        doc = DocxTemplate(template_path)
    except Exception as e:
        return {"messages": [AIMessage(content=f"❌ 模板加载失败: {e}")]}

    render_context = state.get("generated_content", {})
    
    if not render_context:
        print("⚠️ 警告: generated_content 为空。")

    # -------------------------------------------------------
    # 3. 处理 Base64 图片
    # -------------------------------------------------------
    # 你的模板是 {% for item in var_A_1_images %}{{ item.img }}...
    # 这里会自动把 render_context['var_A_1_images'][i]['img'] 的字符串变成图片对象
    try:
        print("DEBUG:正在处理上下文中的 Base64 图片...")
        process_images_in_context(doc, render_context)
    except Exception as e:
        print(f"⚠️ 图片预处理过程出现非致命错误: {e}")

    # -------------------------------------------------------
    # 4. 配置输出路径
    # -------------------------------------------------------
    output_base_dir = Path("/home/xidian/open-webui-data/open-webui-static/reports")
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
<<<<<<< HEAD
        # print(f"DEBUG: 渲染数据 Keys: {list(render_context.keys())}")
=======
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
>>>>>>> 050d3f5b88d4ac44fe10f8ab1958affb009f6087
        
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
<<<<<<< HEAD
        error_details = traceback.format_exc()
        print(f"❌ 渲染过程发生异常:\n{error_details}")
        return {"messages": [AIMessage(content=f"❌ **报告生成失败**\n错误: `{str(e)}`")]}
=======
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
>>>>>>> 050d3f5b88d4ac44fe10f8ab1958affb009f6087

workflow = StateGraph(ReportState)
workflow.add_node("rendering", node_render)
workflow.set_entry_point("rendering")
workflow.add_edge("rendering", END)
agent = workflow.compile()