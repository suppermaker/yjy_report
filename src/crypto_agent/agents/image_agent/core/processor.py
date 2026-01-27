from http import HTTPStatus
import json
import dashscope
from .config import DASHSCOPE_API_KEY, MODEL_CONFIG

# --- 1. 定义新的分类体系 ---
# 键是模型输出的 category_code，值是对应的 State 变量名
# --- 1. 定义新的分类体系 (基于 GB/T 39786-2021 报告标准结构) ---
SECTION_MAPPING = {
    # === 第一部分：系统概况 ===
    "topology": "var_2_2_images",        # 2.2 网络拓扑图 (含逻辑边界、云平台边界)
    "tool_access": "var_3_2_3_images",   # 3.2.3 测评工具接入点 (探针、镜像口示意图)

    # === 第二部分：附录 A 技术测评证据 (核心部分) ===
    # 注意：这里修正了原代码只将A系列作为物理环境的偏差
    "tech_phys": "var_A_1_images",       # A.1 物理与环境 (机房照片、门禁指纹机、监控屏幕、机柜)
    "tech_net": "var_A_2_images",        # A.2 网络与通信 (VPN界面、Wireshark抓包、SSL证书详情、通信协议配置)
    "tech_device": "var_A_3_images",     # A.3 设备与计算 (操作系统/数据库登录页、堡垒机界面、UKey管理工具、SSH终端)
    "tech_app": "var_A_4_images",        # A.4 应用与数据 (Web应用登录、业务系统界面、数据库密文/加密字段截图)

    # === 第三部分：附录 A/B 管理测评证据 ===
    "mgmt_policy": "var_A_5_images",     # A.5/B 管理制度 (红头文件、制度文档扫描件、发布流程记录)
    "mgmt_people": "var_A_6_images",     # A.6/B 人员管理 (人员考核表、保密协议签字页、培训记录照片)
    "mgmt_build": "var_A_7_images",      # A.7/B 建设运行 (建设方案封面、定级备案证、规划文档)
    "mgmt_emergency": "var_A_8_images",  # A.8/B 应急处置 (应急预案文档、演练签到表、演练照片)

    # === 第四部分：其他常见附件 ===
    "cert_product": "var_certs_images",  # 商用密码产品认证证书 (常见于各章节，如服务器密码机、UKey的证书)
    "qual_agency": "var_agency_images",  # 密评机构/人员资质 (附录B中的机构资质、人员证书)
    "other": "var_attachments_images"    # 兜底分类
}

# --- 2. 优化提示词 ---
SYSTEM_PROMPT = """
你是一名资深的商用密码应用安全性评估（密评）专家。你的任务是精准识别密评报告中的图片证据，并将其归类到对应的测评单元。

请分析用户上传的图片或者从用户上传的文档中提取其中图片，根据**图片内容**和**视觉特征**，从下方可选代码中选择最准确的一个类别返回。

### 可选分类指南：

**1. 系统概况类**
- `topology`: **网络拓扑图**。特征：包含交换机、防火墙、服务器图标，连线，网络区域划分（如"管理区"、"业务区"）。
- `tool_access`: **测评工具接入点示意图**。特征：简单的网络连接示意，通常标注"探针"、"镜像口"或"Wireshark接入位置"。

**2. 技术测评证据类 (重点区分)**
- `tech_phys` (A.1 物理环境): **实地照片**。特征：机房环境、机柜、指纹门禁机、摄像头硬件、消防器材、温湿度监控屏幕。
- `tech_net` (A.2 网络通信): **通信协议分析**。特征：Wireshark/Sniffer**黑色或白色背景的抓包列表**（含 Protocol: TLSv1.2, SM2, TCP 等字样）、VPN客户端登录框、浏览器HTTPS证书详情页。
- `tech_device` (A.3 设备计算): **后台管理界面**。特征：Linux/Windows**命令行终端** (SSH)、数据库管理工具 (Navicat/Oracle)、堡垒机运维界面、UKey管理工具界面、服务器密码机管理后台。
- `tech_app` (A.4 应用数据): **业务系统界面**。特征：Web应用系统的**登录页面**（含验证码）、业务数据列表、数据库表结构截图（显示**密文/乱码**数据）。

**3. 管理测评证据类**
- `mgmt_policy` (A.5 制度): **文档扫描件**。特征：带有**红头**的文件首页、目录页、制度发布流程签批单。
- `mgmt_people` (A.6 人员): **人员记录**。特征：包含人名列表的表格、**手写签名**的保密协议、考试试卷、培训现场照片。
- `mgmt_build` (A.7 建设): **项目文档**。特征：密码应用方案封面、专家评审意见表、等保定级备案证明。
- `mgmt_emergency` (A.8 应急): **应急记录**。特征：标题含"应急预案"的文档、应急演练签到表、演练过程照片。

**4. 资质证书类**
- `cert_product`: **产品证书**。特征：标题为"商用密码产品认证证书"的扫描件，含国密局公章，通常有型号如 SJK、SJJ 等。
- `qual_agency`: **机构/人员资质**。特征：密评人员考核证书、实验室资质认定证书 (CMA/CNAS)。

### 输出要求
请直接返回 JSON 格式，不要包含 Markdown 格式标记（如 ```json）：
{
    "category_code": "上述分类代码之一",
    "description": "简要描述图片内容'",
    "extracted_text": "图片中识别到的关键文字（如标题、图注或核心字段）"
}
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