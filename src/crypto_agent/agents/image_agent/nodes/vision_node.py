import json
from langchain_core.messages import AIMessage
from ..utils.extractor import extract_image_data_from_message
from ..core.processor import call_qwen_vl


async def vision_node(state):
    """
    优化后的图节点：分离数据与描述
    """
    messages = state.messages if hasattr(state, 'messages') else []
    if not messages:
        return {"messages": [AIMessage(content="错误：未收到任何消息输入")]}

    last_msg = messages[-1]
    content = last_msg.content

    # 1. 提取图片 Base64
    image_data = extract_image_data_from_message(content)
    if not image_data:
        return {"messages": [AIMessage(content="未检测到图片数据")]}

    # 2. 调用模型进行密评分析
    analysis_result = call_qwen_vl(image_data)

    if "error" in analysis_result:
        return {"messages": [AIMessage(content=f"图片分析失败: {analysis_result['error']}")]}

    # 3. 构造轻量化的消息(避免 Token 溢出)
    ai_summary = (
        f"【图片分析完成】\n"
        f"建议章节：{analysis_result.get('report_section')}\n"
        f"内容描述：{analysis_result.get('description')}\n"
        f"关键信息：{analysis_result.get('extracted_text')}"
    )

    # 4. 将 Base64 存入 State
    # 后续节点可以根据需要去 image_assets 拿数据
    return {
        "messages": [AIMessage(content=ai_summary)],
        "last_image_assets": {
            "base64": image_data,
            "metadata": analysis_result
        }
    }