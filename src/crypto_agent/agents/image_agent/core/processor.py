from http import HTTPStatus
import json
import dashscope
from .config import DASHSCOPE_API_KEY, MODEL_CONFIG

# --- 1. 定义新的分类体系 ---
# 键是模型输出的 category_code，值是对应的 State 变量名
SECTION_MAPPING = {
    # 核心图表
    "topology": "var_2_2_images",  # 2.2 网络拓扑图
    "tool_access": "var_3_2_3_images",  # 3.2.3 测评工具接入点

    # 附录 A: 物理环境与资产
    "A_1": "var_A_1_images",  # 物理门禁/机房环境
    "A_2": "var_A_2_images",  # 视频监控/防盗报警
    "A_3": "var_A_3_images",  # 灭火设备/温湿度控制
    "A_4": "var_A_4_images",  # 电力供应/UPS
    "A_5": "var_A_5_images",  # 电磁屏蔽
    "A_6": "var_A_6_images",  # 资产标签/设备列表
    "A_7": "var_A_7_images",  # 介质管理
    "A_8": "var_A_8_images",  # 线路铺设/配线架

    # 附录 B: 管理制度与人员
    "B_1": "var_B_1_images",  # 人员管理/访客记录
    "B_2": "var_B_2_images",  # 培训记录/考核试卷
    "B_3": "var_B_3_images",  # 建设管理/合同/方案
    "B_4": "var_B_4_images",  # 运维管理记录
    "B_5": "var_B_5_images",  # 应急预案/演练记录

    # 兜底
    "other": "var_attachments_images"
}

# --- 2. 优化提示词 ---
SYSTEM_PROMPT = """
你是一个商用密码应用安全性评估(密评)的专家助手。
请分析图片内容，并将其归类到准确的密评报告章节中。

请根据以下规则进行分类（返回对应的代码）：
- 'topology': 网络拓扑图、系统结构图 (对应 2-2章节)
- 'tool_access': 测评工具接入点、探针接入位置示意图 (对应 3-2-3章节)
- 'A_1' 到 'A_8': 附录A 物理环境（A_1机房/门禁, A_2监控, A_3消防/空调, A_4电力/UPS, A_6设备标签等）
- 'B_1' 到 'B_5': 附录B 管理制度（B_1人员访客, B_2培训, B_3建设文档, B_4运维记录, B_5应急演练）
- 'other': 无法识别或不属于上述分类
"""


def format_image_data(raw_base64: str) -> str:
    if raw_base64.startswith("data:image"):
        return raw_base64
    return f"data:image/jpeg;base64,{raw_base64}"


def call_qwen_vl(base64_str: str) -> dict:
    """
    调用模型，返回结构化分类结果
    """
    try:
        dashscope.api_key = DASHSCOPE_API_KEY
        img_uri = format_image_data(base64_str)

        prompt_text = (
            f"请分析图片并返回JSON。\n"
            f"可选代码: {list(SECTION_MAPPING.keys())}\n"
            f"JSON结构: {{ 'category_code': '代码', 'description': '简短描述(用于图注)', 'extracted_text': '关键文字' }}"
        )

        messages = [
            {"role": "system", "content": [{"text": SYSTEM_PROMPT}]},
            {"role": "user", "content": [{"image": img_uri}, {"text": prompt_text}]}
        ]

        # 复制配置并移除 stream
        call_params = MODEL_CONFIG.copy()
        call_params.pop('stream', None)

        response = dashscope.MultiModalConversation.call(
            messages=messages,
            stream=False,
            **call_params
        )

        if response.status_code == HTTPStatus.OK:
            content = response.output.choices[0].message.content
            raw_text = content[0]['text'] if isinstance(content, list) else str(content)
            clean_json = raw_text.replace("```json", "").replace("```", "").strip()

            try:
                data = json.loads(clean_json)
                code = data.get('category_code', 'other')
                # 核心步骤：直接返回映射后的变量名
                data['target_variable'] = SECTION_MAPPING.get(code, "var_attachments_images")
                return data
            except json.JSONDecodeError:
                return {
                    "target_variable": "var_attachments_images",
                    "description": "解析失败的图片",
                    "extracted_text": raw_text
                }
        else:
            return {"error": f"API Error: {response.code}"}

    except Exception as e:
        return {"error": f"Exception: {str(e)}"}