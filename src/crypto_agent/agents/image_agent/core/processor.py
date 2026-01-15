from http import HTTPStatus
import dashscope
from .config import DASHSCOPE_API_KEY, MODEL_CONFIG


def format_image_data(raw_base64: str) -> str:
    """清洗数据"""
    if raw_base64.startswith("data:image"):
        return raw_base64
    return f"data:image/jpeg;base64,{raw_base64}"


def call_qwen_vl(base64_str: str) -> str:
    """调用千问 VL 模型"""
    try:
        # 设置 API Key
        dashscope.api_key = DASHSCOPE_API_KEY

        img_uri = format_image_data(base64_str)
        messages = [
            {
                "role": "user",
                "content": [
                    {"image": img_uri},
                    {"text": "分析图片内容。如果是文档，提取文字；如果是图表，分析数据。直接输出结果。"}
                ]
            }
        ]

        response = dashscope.MultiModalConversation.call(
            **MODEL_CONFIG,
            messages=messages
        )

        if response.status_code == HTTPStatus.OK:
            content_list = response.output.choices[0].message.content
            return "".join(item.get("text", "") for item in content_list if "text" in item)
        else:
            return f"API Error: {response.code} - {response.message}"

    except Exception as e:
        return f"Exception: {str(e)}"