from typing import Optional, List, Dict, Any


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