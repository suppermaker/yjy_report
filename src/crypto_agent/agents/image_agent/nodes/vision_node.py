from langchain_core.messages import AIMessage
from ..utils.extractor import extract_image_data_from_message
from ..core.processor import call_qwen_vl


async def vision_node(state):
    """图节点：处理图片分析"""
    messages = state.messages if hasattr(state, 'messages') else []

    if not messages:
        return {"messages": [AIMessage(content="错误：未收到任何消息输入")]}

    # 获取最后一条消息
    last_msg = messages[-1]
    content = last_msg.content if hasattr(last_msg, 'content') else str(last_msg)

    # 提取图片数据
    image_data = extract_image_data_from_message(content)

    # 调试日志
    if image_data:
        print(f"✅ [Vision Agent] 成功提取图片数据，长度: {len(image_data)}")
    else:
        print(f"❌ [Vision Agent] 未能提取图片数据")
        return {"messages": [AIMessage(content="未检测到图片数据")]}

    # 调用模型处理
    result_text = call_qwen_vl(image_data)
    print(f"✅ [Vision Agent] 图片分析完成，结果长度: {len(result_text)}")

    return {"messages": [AIMessage(content=result_text)]}