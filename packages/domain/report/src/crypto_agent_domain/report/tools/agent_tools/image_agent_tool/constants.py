from __future__ import annotations

import os

from ...sessions import default_report_image_session_dir


IMAGE_AGENT_TOOL_NAME = "image_agent_tool"
IMAGE_AGENT_MAX_RESULT_SIZE_CHARS = 200_000
IMAGE_AGENT_EMPTY_SUMMARY = "本次未检测到可分析图片。"

# 兼容旧导出：实际读写已统一到 workflows/image/nodes/sessions_data。
SESSIONS_DIR = default_report_image_session_dir()
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)

MAX_FILE_AGE_SECONDS = 7 * 24 * 60 * 60
MAX_STORAGE_SIZE_MB = 10_240

OPENWEBUI_BASE_URL = os.getenv("OPENWEBUI_BASE_URL", "http://127.0.0.1:3081")
OPENWEBUI_API_KEY = os.getenv("OPENWEBUI_API_KEY", "")
OPENWEBUI_BASE_API = os.getenv("OPENWEBUI_BASE_API", "")
CRYPTO_AGENT_SECRET = os.getenv("CRYPTO_AGENT_SECRET", "")

CANDIDATE_UPLOAD_DIRS = [
    "/home/xidian/open-webui-data/uploads",
    "/home/xidian/zxe/CryptoAgent/data/uploads",
    "/app/backend/data/uploads",
]

READABLE_NAMES = {
    "var_B_1_table_1": "表B-1 委托证明文件",
    "var_B_2_1": "表B-2 旅住宿票证",
    "var_B_2_table_2": "表B-3 进场记录",
    "var_B_3_table_1": "表B-4 现场测评授权书",
    "var_B_3_table_2": "表B-4 风险告知书",
    "var_B_3_table_3": "表B-5 测评方案评审",
    "var_B_3_table_4": "表B-6 密评报告评审",
    "var_B_4_1_images": "表B-8 人员考核证明",
    "var_B_5_table_1": "表B-9 系统定级备案",
    "var_2_2_images": "网络拓扑图",
    "var_3_2_3_images": "测评工具接入点",
    "var_A_1_images": "物理与环境安全",
    "var_A_2_images": "网络与通信安全",
    "var_A_3_images": "设备与计算安全",
    "var_A_4_images": "应用与数据安全",
    "var_A_5_images": "管理制度",
    "var_A_6_images": "人员管理",
    "var_A_7_images": "建设与运行",
    "var_A_8_images": "应急处置",
    "var_certs_images": "商密产品证书",
    "var_agency_images": "机构资质",
    "var_attachments_images": "其他附件",
}

SECTION_MAPPING = {
    "doc_delegation": "var_B_1_table_1",
    "doc_travel": "var_B_2_1",
    "doc_entry_log": "var_B_2_table_2",
    "doc_auth": "var_B_3_table_1",
    "doc_risk": "var_B_3_table_2",
    "doc_scheme_review": "var_B_3_table_3",
    "doc_report_review": "var_B_3_table_4",
    "doc_personnel_cert": "var_B_4_1_images",
    "doc_level_filing": "var_B_5_table_1",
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
    "other": "var_attachments_images",
}
