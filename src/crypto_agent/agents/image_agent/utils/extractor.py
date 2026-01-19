from typing import Optional
import base64
from io import BytesIO
import pdfplumber  # 假设你的环境有此库（或用 PyMuPDF 替代）
from openpyxl import load_workbook
from docx import Document
from PIL import Image
import os  # 用于路径处理


def extract_image_data_from_message(message_content) -> Optional[str]:
    """
    从消息内容中提取图片Base64数据
    """
    if not message_content:
        return None

    # 处理列表格式 (OpenWebUI标准格式)
    if isinstance(message_content, list):
        for item in message_content:
            if isinstance(item, dict):
                if item.get('type') == 'image_url':
                    url = item.get('image_url', {}).get('url', '')
                    if url and url.startswith('data:image'):
                        return url
                elif 'image' in item:
                    return item.get('image')

    # 处理字符串格式
    elif isinstance(message_content, str):
        if message_content.startswith('data:image'):
            return message_content
        if len(message_content) > 1000 and not message_content.startswith('data:'):
            return f'data:image/jpeg;base64,{message_content}'

    # 处理字典格式
    elif isinstance(message_content, dict):
        if message_content.get('type') == 'image_url':
            url = message_content.get('image_url', {}).get('url', '')
            if url and url.startswith('data:image'):
                return url

    return None


