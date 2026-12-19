from __future__ import annotations

import base64
import io
import json
from http import HTTPStatus
from typing import Any

import docx
import fitz
import openpyxl

from crypto_agent_domain.report.integrations import (
    build_default_report_client_provider,
    get_report_vision_model_name,
    report_llm_extra_body,
)
from .constants import SECTION_MAPPING


_CLIENT_PROVIDER = build_default_report_client_provider()

MODEL_CONFIG = {
    "temperature": 0.01,
    "top_p": 0.1,
    "max_tokens": 4096,
}

SYSTEM_PROMPT = """
你是一名密评专家。请分析图片并返回JSON分类与数据提取结果。

### 重点关注：附录B 结构化数据提取
如果图片属于以下类别，必须提取 `structured_data` 字段，且 Key 必须完全一致，如果没有或者是空的就用\\来代替：

1. `doc_delegation` (表B-1 委托证明):
   - 适用范围: **合同、委托书、技术服务协议** (注意：差旅发票不属于此类)。
   - 提取字段: `type` (文件类型，如"合同"), `date` (签订时间), `firm` (委托单位), `money` (委托金额/项目总价), `unit_price` (单价)
2. `doc_entry_log` (表B-3 进出场记录):
   - 适用范围: 进场记录表、会议签到表、出场记录表、现场人员测试照片（如果有人像是在电脑前工作一般是在测试，不要归类到tech_phys里）、测评现场接收\\归还文档清单。
   - 提取字段: `date_in` (入场时间), `date_out` (离场时间), `firm` (单位), `site` (地点), `personnel` (人员姓名)
3. `doc_scheme_review` (方案评审表) / `doc_level_filing` (定级备案):
   - 提取字段: `name` (方案名称或系统名称), `date` (时间)
4. `doc_report_review` (报告评审表):
   - 提取字段: `date` (时间)

### 其他类别 (仅需分类):
**1. 系统概况类**
- `topology`: **网络拓扑图**。特征：包含交换机、防火墙、服务器图标，连线，网络区域划分（如"管理区"、"业务区"）。
- `tool_access`: **测评工具接入点示意图**。特征：简单的网络连接示意，通常标注"探针"、"镜像口"或"Wireshark接入位置"。

**2. 技术测评证据类 (重点区分)**
- `tech_phys` (A.1 物理环境): **实地照片**。特征：机房环境（一般不包括人，如果有人像是在电脑前工作一般是在测试，放到doc_entry_log）、机柜、指纹门禁机、摄像头硬件、消防器材、温湿度监控屏幕。
- `tech_net` (A.2 网络通信): **通信协议分析**。特征：Wireshark/Sniffer**黑色或白色背景的抓包列表**（含 Protocol: TLSv1.2, SM2, TCP 等字样）、VPN客户端登录框、浏览器HTTPS证书详情页。
- `tech_device` (A.3 设备计算): **后台管理界面**。特征：Linux/Windows**命令行终端** (SSH)、数据库管理工具 (Navicat/Oracle)、堡垒机运维界面、UKey管理工具界面、服务器密码机管理后台。
- `tech_app` (A.4 应用数据): **业务系统界面**。特征：Web应用系统的**登录页面**（含验证码）、业务数据列表、数据库表结构截图（显示**密文/乱码**数据）。

**3. 管理测评证据类 (附录 A.5 - A.8)**
- `mgmt_policy` (A.5 制度): **红头文件**。特征：带有红色标题的文件首页、目录页、制度发布流程签批单。
- `mgmt_people` (A.6 人员): **人员管理记录**。特征：培训制度内容及记录、岗位责任制度内容、上岗人员培训制度、岗位人员保密制度等信息。
- `mgmt_build` (A.7 建设): **项目建设文档**。特征：密码应用方案封面、专家评审意见表（非附录B格式）、建设规划文档。
- `mgmt_emergency` (A.8 应急): **应急处置记录**。特征：标题含"应急预案"的文档、应急演练签到表、演练过程照片、应急事件处置记录。
**4. 资质与证书类**
- `cert_product`: **商用密码产品认证证书**。特征：标题明确，含国密局公章，通常有型号如 SJK、SJJ 等。
- `qual_agency`: **机构资质证书**。特征：实验室资质认定证书 (CMA/CNAS) 或机构整体资质（注意：个人密评人员证书请归类为 `doc_personnel_cert`）。
**5. 附录B里的但是纯图片类**
- `doc_travel`: **差旅票据**。特征：**增值税发票** (住宿/餐饮)、**火车票**、**机票**、滴滴行程单。
- `doc_auth`: **现场测评授权书**。
  判定特征（必须同时满足）：
  1. 明确出现“授权”“同意你方开展”“允许进行现场测评”等授权性表述；
  2. 授权对象明确（如：授权某某公司 / 某测评机构）；
  3. 授权事项是“现场测评 / 密码测评 / 测试工作”本身。
  ❗如果文件仅说明风险、注意事项、责任划分，即使有单位签字，也【不能】归为 doc_auth。
- `doc_risk`: **风险告知书 / 风险说明文件**。
  判定特征（满足其一即可）：
  - 标题或正文包含“风险”“风险告知”“可能带来的风险”“风险及处理方法”等；
  - 内容以“风险说明 + 应对措施”为主，而非授权行为；
  - 文件目的是告知、提醒、说明风险，而不是授权或同意。
- `doc_personnel_cert`: 密评人员考试合格证/个人证书。
### 输出格式
{
    "category_code": "上述代码之一",
    "description": "简短描述",
    "category_name": "概括出来的图片名称",
    "structured_data": { ... }
}
注意：所有识别不出来的字段全部填为空字符串
如果不需要提取数据，structured_data 保持为空对象
"""


def _bytes_to_base64_data_uri(image_bytes: bytes, mime_type: str = "image/jpeg") -> str:
    """将原始图片字节统一编码为 data-uri。"""
    b64_str = base64.b64encode(image_bytes).decode("utf-8")
    return f"data:{mime_type};base64,{b64_str}"


def extract_all_images_from_message(message_content: Any) -> list[str]:
    """从多模态消息内容中提取聊天内联图片。"""
    images: list[str] = []
    if not message_content:
        return images
    if isinstance(message_content, list):
        for item in message_content:
            if isinstance(item, dict):
                if item.get("type") == "image_url":
                    url = item.get("image_url", {}).get("url", "")
                    if isinstance(url, str) and url.startswith("data:image"):
                        images.append(url)
                elif item.get("image"):
                    images.append(str(item["image"]))
    elif isinstance(message_content, dict):
        if message_content.get("type") == "image_url":
            url = message_content.get("image_url", {}).get("url", "")
            if isinstance(url, str) and url.startswith("data:image"):
                images.append(url)
    elif isinstance(message_content, str) and message_content.startswith("data:image"):
        images.append(message_content)
    return images


def extract_images_from_stream(file_bytes: bytes, filename: str) -> list[str]:
    """从支持的文档/图片文件字节流中提取图片。"""
    if not file_bytes:
        return []
    ext = os.path.splitext(filename)[1].lower()
    file_stream = io.BytesIO(file_bytes)
    images: list[str] = []
    try:
        if ext == ".pdf":
            doc = fitz.open(stream=file_bytes, filetype="pdf")
            for page_index in range(len(doc)):
                page = doc[page_index]
                for img in page.get_images():
                    xref = img[0]
                    base_image = doc.extract_image(xref)
                    if len(base_image["image"]) >= 1024:
                        mime = f"image/{base_image['ext']}"
                        images.append(_bytes_to_base64_data_uri(base_image["image"], mime))
            doc.close()
        elif ext in [".docx", ".doc"]:
            document = docx.Document(file_stream)
            for rel in document.part.rels.values():
                if "image" in rel.target_ref:
                    image_bytes = rel.target_part.blob
                    if len(image_bytes) >= 1024:
                        images.append(_bytes_to_base64_data_uri(image_bytes, rel.target_part.content_type))
        elif ext in [".xlsx", ".xlsm"]:
            wb = openpyxl.load_workbook(file_stream)
            for sheet in wb.worksheets:
                if hasattr(sheet, "_images"):
                    for img in sheet._images:
                        if hasattr(img, "ref"):
                            img.ref.seek(0)
                            img_data = img.ref.read()
                            if len(img_data) >= 1024:
                                images.append(_bytes_to_base64_data_uri(img_data, "image/png"))
        elif ext in [".jpg", ".jpeg", ".png", ".bmp", ".webp"]:
            mime = "image/png" if ext == ".png" else "image/jpeg"
            images.append(_bytes_to_base64_data_uri(file_bytes, mime))
    except Exception:
        return []
    return images


def call_qwen_vl(base64_str: str) -> dict[str, Any]:
    """调用视觉模型并把分类码映射到内部变量。"""
    image_url = base64_str if base64_str.startswith("data:image") else f"data:image/jpeg;base64,{base64_str}"
    client = _CLIENT_PROVIDER.build_report_openai_client()
    try:
        response = client.chat.completions.create(
            model=get_report_vision_model_name(),
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"请分析图片。JSON分类代码库：{list(SECTION_MAPPING.keys())}。"},
                        {"type": "image_url", "image_url": {"url": image_url}},
                    ],
                },
            ],
            temperature=MODEL_CONFIG["temperature"],
            top_p=MODEL_CONFIG["top_p"],
            max_tokens=MODEL_CONFIG["max_tokens"],
            response_format={"type": "json_object"},
            extra_body=report_llm_extra_body(),
        )
        content = response.choices[0].message.content or "{}"
        data = json.loads(content.replace("```json", "").replace("```", "").strip())
        code = data.get("category_code", "other")
        return {
            "target_variable": SECTION_MAPPING.get(code, "var_attachments_images"),
            "description": data.get("description", "无描述"),
            "category_name": data.get("category_name", "附件"),
            "structured_data": data.get("structured_data", {}),
            "category_code": code,
        }
    except Exception as exc:
        return {"error": f"{exc}"}


def call_qwen_text(prompt: str, max_tokens: int = 100, temperature: float = 0.1) -> str:
    """轻量文本调用，用于识别是否是提图意图。"""
    client = _CLIENT_PROVIDER.build_report_openai_client()
    response = client.chat.completions.create(
        model=get_report_vision_model_name(),
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
        top_p=MODEL_CONFIG["top_p"],
        max_tokens=max_tokens,
        response_format={"type": "json_object"},
        extra_body=report_llm_extra_body(),
    )
    return (response.choices[0].message.content or "").replace("```json", "").replace("```", "").strip()
