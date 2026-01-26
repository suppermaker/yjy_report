import os
import json
import time
import asyncio
import re
from typing import List
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from ..core.processor import call_qwen_vl
from ..utils.extractor import extract_all_images_from_message, extract_images_from_local_file

# ================= 配置区域 =================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STORAGE_DIR = os.path.join(BASE_DIR, "sessions_data")
os.makedirs(STORAGE_DIR, exist_ok=True)
MAX_FILE_AGE_SECONDS = 24 * 60 * 60

# 路径搜寻候选目录
CANDIDATE_UPLOAD_DIRS = [
    "/home/xidian/open-webui-data/uploads",
    "/home/xidian/zxe/CryptoAgent/data/uploads",
    "/app/backend/data/uploads",
]

READABLE_NAMES = {
    # === 系统概况 ===
    "var_2_2_images": "🗺️ 网络拓扑图 / 系统边界 (2.2章节)",
    "var_3_2_3_images": "🔌 测评工具接入点 (3.2.3章节)",

    # === 技术测评 (Technology) ===
    # 对应 GB/T 39786 的四个技术层面
    "var_A_1_images": "🏢 物理与环境安全 (附录A.1 - 机房/门禁/监控)",
    "var_A_2_images": "🌐 网络与通信安全 (附录A.2 - VPN/抓包/SSL)",
    "var_A_3_images": "💻 设备与计算安全 (附录A.3 - 操作系统/数据库/堡垒机)",
    "var_A_4_images": "📱 应用与数据安全 (附录A.4 - 业务系统/密文数据)",

    # === 管理测评 (Management) ===
    # 对应 GB/T 39786 的四个管理层面
    "var_A_5_images": "📜 管理制度 (附录A.5/B - 制度文档/红头文件)",
    "var_A_6_images": "👥 人员管理 (附录A.6/B - 培训/考核/保密协议)",
    "var_A_7_images": "🏗️ 建设与运行 (附录A.7/B - 规划方案/合同/维护记录)",
    "var_A_8_images": "🚨 应急处置 (附录A.8/B - 应急预案/演练记录)",

    # === 资质与附件 ===
    "var_certs_images": "💮 商密产品认证证书 (各章节涉及)",
    "var_agency_images": "🎖️ 密评机构与人员资质 (附录B)",
    "var_attachments_images": "📂 其他附件 / 未分类图片"
}


# ================= 辅助函数 =================
def get_session_file_path(thread_id: str) -> str:
    safe_id = re.sub(r'[^a-zA-Z0-9_\-]', '_', thread_id) or "default_user"
    return os.path.join(STORAGE_DIR, f"{safe_id}.json")


def load_session_data(file_path: str) -> dict:
    if not os.path.exists(file_path): return {}
    try:
        if time.time() - os.path.getmtime(file_path) > MAX_FILE_AGE_SECONDS:
            os.remove(file_path)
            return {}
        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}


def save_session_data(file_path: str, data: dict):
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"❌ 写入失败: {e}")


def _resolve_file_path(file_info: dict) -> str:
    raw_path = file_info.get("path")
    file_id = file_info.get("id", "")
    filename = file_info.get("filename", "") or file_info.get("name", "")

    if raw_path and os.path.exists(raw_path): return raw_path

    possible_names = []
    if file_id and filename: possible_names.append(f"{file_id}_{filename}")
    if file_id: possible_names.append(file_id)
    if filename: possible_names.append(filename)

    for search_dir in CANDIDATE_UPLOAD_DIRS:
        if not os.path.exists(search_dir): continue
        for name in possible_names:
            full_path = os.path.join(search_dir, name)
            if os.path.exists(full_path): return full_path
    return None


# ================= 主逻辑 Node =================
async def vision_node(state, config: RunnableConfig):
    thread_id = config.get("configurable", {}).get("thread_id", "default_user")
    print(f"\n======== [Vision Node] Thread: {thread_id} ========")

    session_file = get_session_file_path(thread_id)
    current_storage = load_session_data(session_file)

    all_images = []
    # 标记：是否包含文档任务
    is_document_task = False

    # 1. 聊天记录提取
    if state.get("messages"):
        chat_imgs = extract_all_images_from_message(state["messages"][-1].content)
        if chat_imgs: all_images.extend(chat_imgs)

    # 2. 文档文件提取
    items_to_process = []
    processed = state.get("file_content", [])
    if isinstance(processed, list):
        items_to_process.extend([i for i in processed if isinstance(i, dict)])

    raw_list = state.get("file_list", [])
    if isinstance(raw_list, dict) and "files" in raw_list:
        raw_list = raw_list["files"]
    elif not isinstance(raw_list, list):
        raw_list = [raw_list] if raw_list else []

    processed_ids = {i.get("id") for i in items_to_process if i.get("id")}
    for item in raw_list:
        if isinstance(item, dict) and item.get("id") not in processed_ids:
            items_to_process.append(item)

    if items_to_process:
        is_document_task = True  # 标记为文档任务
        print(f"📂 扫描文档: {len(items_to_process)} 个文件信息")
        for file_info in items_to_process:
            real_path = _resolve_file_path(file_info)
            if real_path:
                print(f"📖 读取文件: {os.path.basename(real_path)}")
                doc_imgs = extract_images_from_local_file(real_path)
                if doc_imgs:
                    all_images.extend(doc_imgs)
                    print(f"   => 提取图片: {len(doc_imgs)} 张")

    if not all_images:
        print("📭 无新图片")
        return {"report_images": current_storage}

    # 3. AI 分析
    print(f"📸 开始分析 {len(all_images)} 张图片...")
    tasks = [asyncio.to_thread(call_qwen_vl, img) for img in all_images]
    results = await asyncio.gather(*tasks)

    # 4. 处理与存储
    new_added = 0
    output_details = []

    for i, (img_b64, res) in enumerate(zip(all_images, results)):
        if "error" in res:
            if not is_document_task:  # 仅在非文档模式下记录详细错误到输出
                output_details.append(f"❌ 图片 {i + 1}: 分析失败")
            continue

        target_var = res.get('target_variable', 'var_attachments_images')
        description = res.get('description', '无描述')

        if target_var not in current_storage: current_storage[target_var] = []
        current_storage[target_var].append({"img": img_b64, "txt": description})
        new_added += 1

        # 准备输出文案
        output_details.append(
            f"🖼️ **图片 {i + 1}** -> `{READABLE_NAMES.get(target_var, target_var)}`\n"
            f"> {description}"
        )

    # 5. 落盘保存
    save_session_data(session_file, current_storage)

    # --- 返回逻辑区分 ---
    # 如果是文档任务，保持静默（只更新 State，不返回 messages）
    if is_document_task:
        print(f"✅ 文档图片已归档 {new_added} 张")
        return {
            "report_images": current_storage
        }

    # 如果是纯图片上传，返回详细汇报
    response_text = f"✅ 成功归档 {new_added} 张图片！\n\n" + "\n\n".join(
        output_details) if new_added else "⚠️ 图片未被识别，请重试。"

    return {
        "messages": [AIMessage(content=response_text)],
        "report_images": current_storage
    }