import os
import json
import time
import asyncio
import re
from typing import List, Dict, Any
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from ..core.processor import call_qwen_vl
from ..utils.extractor import extract_all_images_from_message, extract_images_from_local_file

# ================= 配置区域 =================
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STORAGE_DIR = os.path.join(BASE_DIR, "sessions_data")
os.makedirs(STORAGE_DIR, exist_ok=True)
MAX_FILE_AGE_SECONDS = 24 * 60 * 60

CANDIDATE_UPLOAD_DIRS = [
    "/home/xidian/open-webui-data/uploads",
    "/home/xidian/zxe/CryptoAgent/data/uploads",
    "/app/backend/data/uploads",
]

# 变量名与其对应的中文名称映射
READABLE_NAMES = {
    # 附录B - 特殊结构
    "var_B_1_table_1": "📑 表B-1 委托证明文件 (含金额/时间)",
    "var_B_2_1": "🏨 表B-2 旅住宿票证 (仅图片)",
    "var_B_2_table_2": "📝 表B-3 进场记录 (含人员/时间)",
    "var_B_3_table_1": "🛡️ 表B-4 现场测评授权书",
    "var_B_3_table_2": "⚠️ 表B-4 风险告知书",
    "var_B_3_table_3": "📊 表B-5 测评方案评审",
    "var_B_3_table_4": "📘 表B-6 密评报告评审",
    "var_B_4_1_images": "👥 表B-8 人员考核证明 (三图一行)",
    "var_B_5_table_1": "🗂️ 表B-9 系统定级备案",

    # 附录A/常规 - 普通列表结构
    "var_2_2_images": "🗺️ 网络拓扑图",
    "var_3_2_3_images": "🔌 测评工具接入点",
    "var_A_1_images": "🏢 物理与环境安全",
    "var_A_2_images": "🌐 网络与通信安全",
    "var_A_3_images": "💻 设备与计算安全",
    "var_A_4_images": "📱 应用与数据安全",
    "var_A_5_images": "📜 管理制度",
    "var_A_6_images": "👥 人员管理",
    "var_A_7_images": "🏗️ 建设与运行",
    "var_A_8_images": "🚨 应急处置",
    "var_certs_images": "💮 商密产品证书",
    "var_agency_images": "🎖️ 机构资质",
    "var_attachments_images": "📂 其他附件"
}


# ================= 结构初始化逻辑 =================

def get_default_b_structure(var_name: str) -> Dict[str, Any]:
    """返回符合用户要求的附录B严格JSON结构"""

    # 1. 含文本提取的复杂表格
    if var_name == "var_B_1_table_1":
        return {
            "text": {
                "type": "/", "date": "/", "firm": "/", "money": "/", "unit_price": "/"
            },
            "images": []
        }
    elif var_name == "var_B_2_table_2":
        return {
            "text": {
                "date_in": "/", "date_out": "/", "firm": "/", "site": "/", "personnel": "/"
            },
            "images": []
        }
    elif var_name in ["var_B_3_table_3", "var_B_5_table_1"]:
        return {
            "text": {"name": "/", "date": "/"},
            "images": []
        }
    elif var_name == "var_B_3_table_4":
        return {
            "text": {"date": "/"},
            "images": []
        }

    # 2. 仅图片的 Wrapper 结构 (Dict with images key)
    elif var_name in ["var_B_2_1", "var_B_3_table_1", "var_B_3_table_2"]:
        return {"images": []}

    # 3. 特殊列表结构 (人员三图)
    elif var_name == "var_B_4_1_images":
        return []  # 这是一个列表，内部包含 {img1, img2, img3} 对象

    return None


def init_complex_vars(data: dict):
    """确保所有附录B变量都存在且结构正确"""
    special_vars = [
        "var_B_1_table_1", "var_B_2_1", "var_B_2_table_2",
        "var_B_3_table_1", "var_B_3_table_2", "var_B_3_table_3",
        "var_B_3_table_4", "var_B_4_1_images", "var_B_5_table_1"
    ]

    for var in special_vars:
        if var not in data:
            data[var] = get_default_b_structure(var)
        # 防止旧数据格式污染 (例如本来应该是Dict变成了List)
        else:
            default = get_default_b_structure(var)
            if isinstance(default, dict) and not isinstance(data[var], dict):
                data[var] = default
            elif isinstance(default, list) and not isinstance(data[var], list):
                data[var] = default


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

    # 关键步骤：初始化附录B的特殊结构
    init_complex_vars(current_storage)

    all_images = []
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
        is_document_task = True
        print(f"📂 扫描文档: {len(items_to_process)} 个文件信息")
        for file_info in items_to_process:
            real_path = _resolve_file_path(file_info)
            if real_path:
                print(f"📖 读取文件: {os.path.basename(real_path)}")
                doc_imgs = extract_images_from_local_file(real_path)
                if doc_imgs:
                    all_images.extend(doc_imgs)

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
            if not is_document_task:
                output_details.append(f"❌ 图片 {i + 1}: 分析失败")
            continue

        target_var = res.get('target_variable', 'var_attachments_images')
        description = res.get('description', '无描述')
        structured_data = res.get('structured_data', {})

        # --- 分支逻辑 ---

        # Case A: 附录B - 复杂表格 (Text + Images)
        if target_var in ["var_B_1_table_1", "var_B_2_table_2", "var_B_3_table_3", "var_B_3_table_4",
                          "var_B_5_table_1"]:
            # 存图片
            current_storage[target_var]["images"].append({
                "img": img_b64, "txt": description
            })
            # 存提取的文本 (如果有非空值)
            if structured_data:
                # 过滤掉不需要的键，只更新 schema 里有的
                valid_keys = current_storage[target_var]["text"].keys()
                clean_data = {k: v for k, v in structured_data.items() if k in valid_keys and v and v != "/"}
                current_storage[target_var]["text"].update(clean_data)

            output_details.append(f"🖼️ [复杂表格] -> `{READABLE_NAMES.get(target_var)}` (已提取字段)")

        # Case B: 附录B - 仅图片容器 (Wrapper)
        elif target_var in ["var_B_2_1", "var_B_3_table_1", "var_B_3_table_2"]:
            current_storage[target_var]["images"].append({
                "img": img_b64, "txt": description
            })
            output_details.append(f"🖼️ [文档图片] -> `{READABLE_NAMES.get(target_var)}`")

        # Case C: 附录B - 人员资质 (三图一行特殊处理)
        elif target_var == "var_B_4_1_images":
            # 逻辑：查找最后一个 item，看是否有空位 (img1->img2->img3)
            # 如果没有空位，创建新 item
            target_list = current_storage[target_var]
            image_obj = {"img": img_b64, "txt": description}

            placed = False
            if target_list:
                last_item = target_list[-1]
                if last_item.get("img1", {}).get("img") == "暂无图片":  # 这一步其实是模板渲染逻辑，这里我们判断 key 是否存在或者为空
                    # 这里为了简化，我们假设 current_storage 存储的是纯净数据，渲染时再处理"暂无图片"
                    # 但为了对齐你的JSON，我们看看结构：
                    # list -> item -> img1, img2, img3.
                    # 我们简单地按顺序填坑。
                    pass

                # 简单填坑逻辑：检查 img1/2/3 是否已有真实数据
                # 注意：init时我们给的是空list []。
                # 如果列表为空，或者最后一个填满了，这就需要新建。

                # 为了简化，我们只判断 key 是否存在。
                if "img1" not in last_item:
                    last_item["img1"] = image_obj
                    placed = True
                elif "img2" not in last_item:
                    last_item["img2"] = image_obj
                    placed = True
                elif "img3" not in last_item:
                    last_item["img3"] = image_obj
                    placed = True

            if not placed:
                # 新建一行，先填 img1
                target_list.append({"img1": image_obj})

            output_details.append(f"🖼️ [人员资质] -> 填入表格")

        # Case D: 常规列表 (附录A, 拓扑图)
        else:
            if target_var not in current_storage:
                current_storage[target_var] = []
            # 确保是 list
            if isinstance(current_storage[target_var], dict):
                current_storage[target_var] = []

            current_storage[target_var].append({
                "img": img_b64, "txt": description
            })
            output_details.append(f"🖼️ [常规证据] -> `{READABLE_NAMES.get(target_var, target_var)}`")

        new_added += 1

    # 5. 落盘保存
    save_session_data(session_file, current_storage)

    if is_document_task:
        print(f"✅ 文档处理完毕")
        return {"report_images": current_storage}

    response_text = f"✅ 成功归档 {new_added} 张图片\n" + "\n".join(output_details) if new_added else "⚠️ 未识别到有效内容"
    return {
        "messages": [AIMessage(content=response_text)],
        "report_images": current_storage
    }