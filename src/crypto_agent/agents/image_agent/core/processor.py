from http import HTTPStatus
import json
import dashscope
from .config import DASHSCOPE_API_KEY, MODEL_CONFIG


# 密评报告图片分类映射表
CRYPTO_IMAGE_TYPES = {
    "topology": "2. 网络和通信安全 - 网络拓扑图",
    "device_photo": "1. 物理和环境安全 - 设备现场照",
    "config_screenshot": "3. 设备和计算安全 - 配置截图",
    "admin_interface": "4. 应用和数据安全 - 管理后台截图",
    "document_scan": "0. 制度与文档扫描件",
    "other": "99. 附件材料"
}

# 密评专家系统提示词
SYSTEM_PROMPT = """
你是一个商用密码应用安全性评估的文档整理专员。
你的任务是：
1. 分析图片内容。
2. **分类**：判断该图片属于密评报告的哪个部分（如：网络拓扑、物理设备、配置截图）。
3. **提取**：提取图片中的关键信息（设备型号、IP地址、加密算法名称）。
"""


def format_image_data(raw_base64: str) -> str:
    """清洗数据，确保包含 data URI scheme"""
    if raw_base64.startswith("data:image"):
        return raw_base64
    return f"data:image/jpeg;base64,{raw_base64}"


def call_qwen_vl(base64_str: str) -> dict:
    """
    调用千问 VL 模型，返回结构化字典 (JSON)
    修复了 'multiple values for keyword argument stream' 的问题
    """
    try:
        dashscope.api_key = DASHSCOPE_API_KEY
        img_uri = format_image_data(base64_str)

        # 构造提示词，强制要求 JSON 结构
        prompt_text = (
            f"请分析这张图片并返回JSON格式数据。\n"
            f"可选类别代码(category_code): {list(CRYPTO_IMAGE_TYPES.keys())}\n"
            f"请严格遵守以下JSON结构返回，不要包含Markdown标记:\n"
            f"{{ \n"
            f"  'category_code': '上述类别代码之一', \n"
            f"  'description': '图片内容的详细技术描述', \n"
            f"  'extracted_text': '图片中可见的关键文字/IP/配置项', \n"
            f"  'risk_tags': ['风险标签1', '风险标签2'] \n"
            f"}}"
        )

        messages = [
            {
                "role": "system",
                "content": [{"text": SYSTEM_PROMPT}]
            },
            {
                "role": "user",
                "content": [
                    {"image": img_uri},
                    {"text": prompt_text}
                ]
            }
        ]

        # 1. 复制一份配置，避免修改全局变量
        call_params = MODEL_CONFIG.copy()

        # 2. 移除可能导致冲突的 stream 参数（如果有）
        call_params.pop('stream', None)

        # 3. 显式设置为 False，确保返回的是单个响应对象而非生成器
        # 这样就不需要使用 for 循环来处理 response 了
        response = dashscope.MultiModalConversation.call(
            messages=messages,
            stream=False,
            **call_params
        )

        if response.status_code == HTTPStatus.OK:
            content_list = response.output.choices[0].message.content
            # 提取文本内容
            if isinstance(content_list, list):
                raw_text = "".join(item.get("text", "") for item in content_list if "text" in item)
            else:
                raw_text = str(content_list)

            # 清洗 Markdown 标记
            clean_json = raw_text.replace("```json", "").replace("```", "").strip()

            try:
                data = json.loads(clean_json)
                # 增强数据：自动补全人类可读的章节名称
                data['report_section'] = CRYPTO_IMAGE_TYPES.get(data.get('category_code'), "99. 待人工分类")
                return data
            except json.JSONDecodeError:
                return {
                    "category_code": "other",
                    "description": raw_text,
                    "extracted_text": "",
                    "risk_tags": [],
                    "report_section": "99. 待人工分类 (解析JSON失败)"
                }
        else:
            return {"error": f"API Error: {response.code} - {response.message}"}

    except Exception as e:
        return {"error": f"Exception: {str(e)}"}