import os
import json
import time
import asyncio
import re
from typing import List
from langchain_core.messages import AIMessage
from langchain_core.runnables import RunnableConfig
from ..utils.extractor import extract_all_images_from_message, extract_images_from_file_content
from ..core.processor import call_qwen_vl

# --- 配置区 ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
# 创建一个专门存历史记录的文件夹
STORAGE_DIR = os.path.join(BASE_DIR, "sessions_data")
os.makedirs(STORAGE_DIR, exist_ok=True)

# 24小时未更新的文件将被清理
MAX_FILE_AGE_SECONDS = 24 * 60 * 60

# --- 中文翻译映射 ---
READABLE_NAMES = {
    "var_2_2_images": "🗺️ 网络拓扑图 (2.2章节)",
    "var_3_2_3_images": "🔌 测评工具接入点 (3.2.3章节)",
    "var_A_1_images": "🚪 物理门禁 / 机房环境 (附录A.1)",
    "var_A_2_images": "📹 视频监控 / 防盗报警 (附录A.2)",
    "var_A_3_images": "🔥 灭火设备 / 温湿度控制 (附录A.3)",
    "var_A_4_images": "⚡ 电力供应 / UPS电源 (附录A.4)",
    "var_A_5_images": "📡 电磁屏蔽设施 (附录A.5)",
    "var_A_6_images": "🏷️ 资产标签 / 设备列表 (附录A.6)",
    "var_A_7_images": "💾 介质管理 (附录A.7)",
    "var_A_8_images": "🧵 线路铺设 / 配线架 (附录A.8)",
    "var_B_1_images": "👥 人员管理 / 访客记录 (附录B.1)",
    "var_B_2_images": "🎓 培训记录 / 考核试卷 (附录B.2)",
    "var_B_3_images": "🏗️ 建设管理 / 合同方案 (附录B.3)",
    "var_B_4_images": "🛠️ 运维管理记录 (附录B.4)",
    "var_B_5_images": "🚨 应急预案 / 演练记录 (附录B.5)",
    "var_attachments_images": "📂 其他附件 / 未分类图片"
}


def get_session_file_path(thread_id: str) -> str:
    """根据 thread_id 生成独立的文件路径"""
    safe_id = re.sub(r'[^a-zA-Z0-9_\-]', '_', thread_id)
    if not safe_id:
        safe_id = "default_user"
    return os.path.join(STORAGE_DIR, f"{safe_id}.json")


def load_session_data(file_path: str) -> dict:
    """加载指定用户的历史"""
    if not os.path.exists(file_path):
        return {}

    try:
        if time.time() - os.path.getmtime(file_path) > MAX_FILE_AGE_SECONDS:
            print(f"🧹 [自动清理] 会话过期: {os.path.basename(file_path)}")
            os.remove(file_path)
            return {}

        with open(file_path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"❌ 读取文件出错: {e}")
        return {}


def save_session_data(file_path: str, data: dict):
    """保存指定用户的历史"""
    try:
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"💾 [独立存储] 已写入: {os.path.basename(file_path)}")
    except Exception as e:
        print(f"❌ 写入失败: {e}")




async def vision_node(state, config: RunnableConfig):
    """
    【分户存储版】同时处理聊天图片和文档图片
    """
    # 1. 获取会话ID
    thread_id = config.get("configurable", {}).get("thread_id", "default_user")
    print(f"\n======== [Vision Node] Thread: {thread_id} ========")

    # 2. 计算专属文件路径
    session_file = get_session_file_path(thread_id)
    current_storage = load_session_data(session_file)
    count = sum(len(v) for v in current_storage.values())
    print(f"📚 用户历史库存: {count} 张")

    # --- 核心修改区开始 ---
    all_images = []

    # 3. 来源 A: 聊天消息中的图片
    messages = state.get("messages", [])
    if messages:
        last_msg = messages[-1]
        chat_images = extract_all_images_from_message(last_msg.content)
        if chat_images:
            all_images.extend(chat_images)
            print(f"💬 从聊天记录提取到 {len(chat_images)} 张图片")

    # 4. 来源 B: 文档解析内容中的图片 (关键修改)
    # 只有当 vector_files 节点运行完，state 里才会有 file_content
    file_content = state.get("file_content")
    file_list = state.get("file_list")
    file = state.get("file")
    print(file_content)
    print(file_list)
    if file_content:
        doc_images = extract_images_from_file_content(file_content)
        if doc_images:
            all_images.extend(doc_images)
            print(f"📄 从文档内容提取到 {len(doc_images)} 张图片")

    # --- 核心修改区结束 ---

    if not all_images:
        print("📭 无新图片 (聊天和文档均无)")
        return {"report_images": current_storage}

    print(f"📸 正在分析 {len(all_images)} 张图片...")

    # 5. AI 分析 (对 all_images 进行处理)
    tasks = [asyncio.to_thread(call_qwen_vl, img) for img in all_images]
    results = await asyncio.gather(*tasks)

    # 6. 处理结果
    new_added = 0
    output_details = []

    for i, (img_b64, res) in enumerate(zip(all_images, results)):
        if "error" in res:
            output_details.append(f"❌ 图片 {i + 1}: 分析失败 - {res['error']}")
            continue

        target_var = res.get('target_variable', 'var_attachments_images')
        description = res.get('description', '无描述')

        # 存入数据
        image_obj = {"img": img_b64, "txt": description}
        if target_var not in current_storage:
            current_storage[target_var] = []
        current_storage[target_var].append(image_obj)
        new_added += 1

        readable_title = READABLE_NAMES.get(target_var, target_var)
        output_details.append(
            f"🖼️ **图片 {i + 1} 分析完成**\n"
            f"> **归档位置**: `{readable_title}`\n"
            f"> **内容识别**: {description}"
        )

    # 7. 写回专属文件
    save_session_data(session_file, current_storage)

    # 8. 返回
    if new_added > 0:
        final_response = f"✅ 已成功归档 {new_added} 张图片！\n\n" + "\n\n".join(output_details)
    else:
        final_response = "⚠️ 图片未被识别，请重试。"

    return {
        "messages": [AIMessage(content=final_response)],
        "report_images": current_storage
    }