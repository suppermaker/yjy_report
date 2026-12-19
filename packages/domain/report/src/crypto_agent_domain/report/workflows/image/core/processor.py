from http import HTTPStatus
import json
from crypto_agent_domain.report.integrations import (
    build_default_report_client_provider,
    get_report_vision_model_name,
    report_llm_extra_body,
)
from .config import MODEL_CONFIG

client = build_default_report_client_provider().build_report_openai_client()

# --- 映射表：Model Category Code -> Variable Name ---
SECTION_MAPPING = {
    # === 附录B (特殊结构) ===
    "doc_delegation": "var_B_1_table_1",  # 委托证明
    "doc_travel": "var_B_2_1",  # 差旅票据 image
    "doc_entry_log": "var_B_2_table_2",  # 进出场记录
    "doc_auth": "var_B_3_table_1",  # 授权书 image
    "doc_risk": "var_B_3_table_2",  # 风险告知 image
    "doc_scheme_review": "var_B_3_table_3",  # 测评方案评审
    "doc_report_review": "var_B_3_table_4",  # 密评报告评审
    "doc_personnel_cert": "var_B_4_1_images",  # 人员资质 (三图一行) image
    "doc_level_filing": "var_B_5_table_1",  # 定级备案

    # === 常规 (普通List) ===
    "topology": "var_2_2_images",
    "tool_access": "var_3_2_3_images",
    "tech_phys": "var_A_1_images",
    "tech_net": "var_A_2_images",
    "tech_device": "var_A_3_images",
    "tech_app": "var_A_4_images",
    "mgmt_policy": "var_A_5_images",
    "mgmt_people": "var_A_6_images",
    "mgmt_build": "var_A_7_images",
    "mgmt_emergency": "var_A_8_images",
    "cert_product": "var_certs_images",
    "qual_agency": "var_agency_images",
    "other": "var_attachments_images"
}

# --- 提示词：严格对应 JSON 字段 ---
SYSTEM_PROMPT = """
你是一名密评专家。请分析图片并返回JSON分类与数据提取结果。

### 重点关注：附录B 结构化数据提取
如果图片属于以下类别，必须提取 `structured_data` 字段，且 Key 必须完全一致，如果没有或者是空的就用\来代替：

1. `doc_delegation` (表B-1 委托证明):
   - 适用范围: **合同、委托书、技术服务协议** (注意：差旅发票不属于此类)。
   - 提取字段: `type` (文件类型，如"合同"), `date` (签订时间), `firm` (委托单位), `money` (委托金额/项目总价), `unit_price` (单价)
2. `doc_entry_log` (表B-3 进出场记录):
   - 适用范围: 进场记录表、会议签到表、出场记录表、现场人员测试照片（如果有人像是在电脑前工作一般是在测试，不要归类到tech_phys里）、测评现场接收\归还文档清单。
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
    "category_name": "概括出来的图片名称",//如果有的图片一看就是封面，那名称一定要是xxx封皮，能够看出属于一个文档里的不同页的图片尽量用相同的名字
    "structured_data": { ... } // 仅针对上述第1-4点需要提取的类
}
注意：所有识别不出来的字段全部填为空字符串
如果不需要提取数据，structured_data 保持为空对象
"""


def format_image_url(base64_str: str) -> str:
    """OpenAI 格式要求完整的 Data URI"""
    if base64_str.startswith("data:image"):
        return base64_str
    # 默认假设是 jpeg，实际模型通常能自适应
    return f"data:image/jpeg;base64,{base64_str}"


def call_qwen_vl(base64_str: str) -> dict:
    try:
        # 1. 准备图片数据
        image_url = format_image_url(base64_str)

        # 2. 构造 OpenAI 格式的消息
        messages = [
            {
                "role": "system",
                "content": SYSTEM_PROMPT
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": f"请分析图片。JSON分类代码库：{list(SECTION_MAPPING.keys())}。"
                    },
                    {
                        "type": "image_url",
                        "image_url": {"url": image_url}
                    }
                ]
            }
        ]

        # 3. 发起调用
        response = client.chat.completions.create(
            model=get_report_vision_model_name(),
            messages=messages,
            temperature=MODEL_CONFIG.get('temperature', 0.1),
            top_p=MODEL_CONFIG.get('top_p', 0.1),
            max_tokens=MODEL_CONFIG.get('max_tokens', 4096),
            response_format={"type": "json_object"},
            extra_body=report_llm_extra_body(),
        )

        # 4. 解析结果
        content = response.choices[0].message.content

        # 清理可能存在的 markdown 标记
        clean_json = content.replace("```json", "").replace("```", "").strip()

        try:
            data = json.loads(clean_json)
            code = data.get('category_code', 'other')

            # 【修改点】：在这里提取 category_name 并加入返回字典
            return {
                'target_variable': SECTION_MAPPING.get(code, "var_attachments_images"),
                'description': data.get('description', '无描述'),
                'category_name': data.get('category_name', ''),  # <--- 新增这一行
                'structured_data': data.get('structured_data', {}),
                'category_code': code
            }
        except json.JSONDecodeError:
            print(f"❌ JSON 解析失败：{content[:100]}...")
            return {
                "target_variable": "var_attachments_images",
                "description": content[:200],
                "category_name": "",  # <--- 失败时也要给个空值，防止报错
                "structured_data": {}
            }

    except Exception as e:
        print(f"❌ API 调用异常：{str(e)}")
        return {"error": f"Exception: {str(e)}"}

def call_qwen_text(prompt: str, max_tokens: int = 100, temperature: float = 0.1) -> str:
    """
    调用 Qwen 文本模型进行意图分类
    """
    try:
        messages = [
            {
                "role": "user",
                "content": prompt
            }
        ]

        response = client.chat.completions.create(
            model=get_report_vision_model_name(),
            messages=messages,
            temperature=temperature,
            top_p=MODEL_CONFIG.get('top_p', 0.1),
            max_tokens=max_tokens,
            response_format={"type": "json_object"},
            extra_body=report_llm_extra_body(),
        )

        content = response.choices[0].message.content
        # 清理 markdown 标记
        clean_json = content.replace("```json", "").replace("```", "").strip()
        return clean_json

    except Exception as e:
        print(f"❌ 文本 API 调用异常：{str(e)}")
        return None