import fitz  # PyMuPDF
import docx
import openpyxl  # 新增: 用于处理 Excel
import base64
import os
import io
from typing import List


# --- 原有的消息提取逻辑保持不变 ---
def extract_all_images_from_message(message_content) -> List[str]:
    """保持你原有的代码不变"""
    images = []
    if not message_content: return images

    if isinstance(message_content, list):
        for item in message_content:
            if isinstance(item, dict):
                if item.get('type') == 'image_url':
                    url = item.get('image_url', {}).get('url', '')
                    if url and url.startswith('data:image'):
                        images.append(url)
                elif 'image' in item:
                    img_data = item.get('image')
                    if img_data:
                        images.append(img_data)
    elif isinstance(message_content, dict):
        if message_content.get('type') == 'image_url':
            url = message_content.get('image_url', {}).get('url', '')
            if url and url.startswith('data:image'):
                images.append(url)
    elif isinstance(message_content, str):
        if message_content.startswith('data:image'):
            images.append(message_content)
    return images


# --- 新增：文档图片提取核心逻辑 ---

def _bytes_to_base64_data_uri(image_bytes, mime_type="image/jpeg"):
    """辅助函数：二进制转 Base64 Data URI"""
    b64_str = base64.b64encode(image_bytes).decode("utf-8")
    return f"data:{mime_type};base64,{b64_str}"


def extract_images_from_pdf(file_path: str) -> List[str]:
    """从 PDF 提取所有图片"""
    images = []
    try:
        doc = fitz.open(file_path)
        for page_index in range(len(doc)):
            page = doc[page_index]
            image_list = page.get_images()

            for img_index, img in enumerate(image_list):
                xref = img[0]
                base_image = doc.extract_image(xref)
                image_bytes = base_image["image"]
                ext = base_image["ext"]  # e.g., 'jpeg', 'png'

                # 过滤太小的图标（可选，例如小于1KB的忽略）
                if len(image_bytes) < 1024:
                    continue

                mime = f"image/{ext}"
                data_uri = _bytes_to_base64_data_uri(image_bytes, mime)
                images.append(data_uri)
                print(
                    f"📄 [PDF] 提取图片: Page {page_index + 1}, Image {img_index + 1}, Size {len(image_bytes) // 1024}KB")
    except Exception as e:
        print(f"❌ PDF 解析失败: {e}")
    return images


def extract_images_from_docx(file_path: str) -> List[str]:
    """从 Word (.docx) 提取所有图片"""
    images = []
    try:
        doc = docx.Document(file_path)
        # Word 中的图片存储在 relationships 中
        for rel in doc.part.rels.values():
            if "image" in rel.target_ref:
                image_bytes = rel.target_part.blob
                content_type = rel.target_part.content_type  # e.g. image/png

                if len(image_bytes) < 1024: continue

                data_uri = _bytes_to_base64_data_uri(image_bytes, content_type)
                images.append(data_uri)
        print(f"📄 [Docx] 提取图片: 共 {len(images)} 张")
    except Exception as e:
        print(f"❌ Docx 解析失败: {e}")
    return images


def extract_images_from_excel(file_path: str) -> List[str]:
    """从 Excel (.xlsx) 提取所有图片"""
    images = []
    try:
        # data_only=True 有助于读取值，但对图片读取影响不大，这里保持默认
        wb = openpyxl.load_workbook(file_path)

        count = 0
        for sheet in wb.worksheets:
            # openpyxl 将浮动图片存储在 _images 私有属性列表中
            # 注意：这包含插入的图片，但不一定包含图表(Charts)
            if hasattr(sheet, '_images'):
                for img in sheet._images:
                    # 获取图片格式 (e.g., 'png', 'jpeg')
                    # 有些版本 img.format 可能为 None，设个默认值
                    ext = img.format.lower() if img.format else 'png'
                    mime_type = f"image/{ext}"

                    # 获取二进制数据
                    # img.ref 通常是一个 io.BytesIO 对象
                    image_bytes = None
                    if hasattr(img, 'ref'):
                        img.ref.seek(0)
                        image_bytes = img.ref.read()
                    # 某些情况或旧版本可能需要通过 PIL Image 对象转换
                    elif hasattr(img, 'image'):
                        # 这是一个 PIL Image 对象
                        buf = io.BytesIO()
                        try:
                            img.image.save(buf, format=ext.upper())
                            image_bytes = buf.getvalue()
                        except:
                            continue

                    if image_bytes and len(image_bytes) > 1024:  # 过滤小于1KB
                        data_uri = _bytes_to_base64_data_uri(image_bytes, mime_type)
                        images.append(data_uri)
                        count += 1

        print(f"📄 [Excel] 提取图片: 共 {count} 张")
    except Exception as e:
        print(f"❌ Excel 解析失败: {e}")
    return images


def extract_images_from_local_file(file_path: str) -> List[str]:
    """统一入口：根据后缀分发处理"""
    if not os.path.exists(file_path):
        print(f"⚠️ 文件不存在: {file_path}")
        return []

    ext = os.path.splitext(file_path)[1].lower()

    if ext == ".pdf":
        return extract_images_from_pdf(file_path)
    elif ext in [".docx", ".doc"]: # 注意: .doc (旧版Word) python-docx 通常不支持，这里主要针对 docx
        return extract_images_from_docx(file_path)
    elif ext in [".xlsx", ".xlsm"]: # 新增 Excel 支持
        return extract_images_from_excel(file_path)
    elif ext in [".jpg", ".jpeg", ".png", ".bmp", ".webp"]:
        # 纯图片文件直接读入
        with open(file_path, "rb") as f:
            file_data = f.read()
            mime = "image/png" if ext == ".png" else "image/jpeg"
            return [_bytes_to_base64_data_uri(file_data, mime)]

    print(f"⚠️ 不支持的文件格式: {ext}")
    return []