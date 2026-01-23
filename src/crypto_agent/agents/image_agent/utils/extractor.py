from typing import Optional, List, Dict, Any
import re

def extract_all_images_from_message(message_content) -> List[str]:
    """
    从消息内容中提取所有图片的Base64数据列表
    """
    images = []

    if not message_content:
        return images

    # 1. 处理列表格式 (OpenWebUI/OpenAI 标准格式)
    if isinstance(message_content, list):
        for item in message_content:
            if isinstance(item, dict):
                # case 1: type: image_url
                if item.get('type') == 'image_url':
                    url = item.get('image_url', {}).get('url', '')
                    if url and url.startswith('data:image'):
                        images.append(url)
                # case 2: direct key 'image'
                elif 'image' in item:
                    img_data = item.get('image')
                    if img_data:
                        images.append(img_data)

    # 2. 处理字典格式 (单个图片对象)
    elif isinstance(message_content, dict):
        if message_content.get('type') == 'image_url':
            url = message_content.get('image_url', {}).get('url', '')
            if url and url.startswith('data:image'):
                images.append(url)

    # 3. 处理纯字符串格式 (通常不建议发长Base64字符串，但为了兼容)
    elif isinstance(message_content, str):
        if message_content.startswith('data:image'):
            images.append(message_content)

    return images


def extract_images_from_file_content(file_content_list: list) -> list[str]:
    """
    从 state['file_content'] (API返回的JSON列表) 中提取图片
    """
    images = []
    if not file_content_list or not isinstance(file_content_list, list):
        return images

    print(f"🔍 正在从 {len(file_content_list)} 个文件解析结果中搜索图片...")

    # 简单的递归搜索或者特定字段搜索
    # 假设图片可能在 'images' 字段，或者混在 'content' 文本中的 markdown data URI

    # 正则匹配 markdown 图片: ![...](data:image/...)
    # 或者直接匹配 base64 字符串 (根据你的API返回结构调整)
    img_pattern = re.compile(r'(data:image/[^;]+;base64,[a-zA-Z0-9+/=]+)')

    for item in file_content_list:
        if not isinstance(item, dict): continue

        # 1. 尝试直接查找 data 里的 images 列表 (如果API有返回)
        data = item.get("data", {})
        if "images" in data and isinstance(data["images"], list):
            for img in data["images"]:
                if isinstance(img, str) and img.startswith("data:image"):
                    images.append(img)

        # 2. 尝试从 content 文本中正则提取 Base64
        content = data.get("content", "")
        if content:
            found = img_pattern.findall(content)
            if found:
                print(f"📄 在文档内容中发现 {len(found)} 张内嵌图片")
                images.extend(found)

        # 3. 如果 API 把图片放在 parsed_result 之类的其他字段，请在这里补充逻辑

    return images