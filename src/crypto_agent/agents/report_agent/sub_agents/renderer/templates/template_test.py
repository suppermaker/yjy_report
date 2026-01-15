import zipfile
import re
import os
import xml.etree.ElementTree as ET
from collections import OrderedDict

# ================= 配置区域 =================
# Word 模板文件路径
TEMPLATE_PATH = "./report_template.docx"

# 是否开启调试模式
DEBUG_MODE = False 
# ===========================================

NS = {
    'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main',
    'mc': 'http://schemas.openxmlformats.org/markup-compatibility/2006'
}

class TemplateSectionValidator:
    def __init__(self, filepath):
        self.filepath = filepath
        self.xml_content = None
        self.report_data = OrderedDict()
        
        # 当前归属的章节名称
        self.current_section = "文档开头 (未命名章节)"

    def read_docx(self):
        if not os.path.exists(self.filepath):
            print(f"❌ 错误: 文件不存在 -> {self.filepath}")
            return False
        try:
            with zipfile.ZipFile(self.filepath, 'r') as z:
                self.xml_content = z.read('word/document.xml').decode('utf-8')
            return True
        except Exception as e:
            print(f"❌ 读取 docx 失败: {e}")
            return False

    def parse(self):
        if not self.xml_content: return

        try:
            root = ET.fromstring(self.xml_content)
            body = root.find('w:body', NS)
            if body is None: return
            
            # 顺序遍历 body 下的所有节点
            for child in body:
                tag = child.tag
                if tag.endswith('}p'):
                    self._process_paragraph(child)
                elif tag.endswith('}tbl'):
                    self._process_table(child)

        except ET.ParseError as e:
            print(f"❌ XML 解析失败: {e}")

    def _process_paragraph(self, p_node):
        text = self._get_node_text(p_node).strip()
        style_id, outline_lvl = self._get_p_style_info(p_node)

        # 获取具体的标题等级 (1, 2 或 None/其他)
        heading_level = self._determine_heading_level(style_id, outline_lvl)

        if DEBUG_MODE and (heading_level or text):
             print(f"[DEBUG] Lv:{str(heading_level):<3} | 文本: {text[:20]:<20} | 样式: {str(style_id)}")

        # 【核心修改逻辑】
        # 只有当标题等级为 1 或 2 时，才切换当前章节名称。
        # 如果是 3级及以下标题，或者正文，保持当前章节名称不变，从而实现归类到上级的功能。
        if heading_level == 1 and text:
            self.current_section = text
            self._ensure_section_key()
            
        elif heading_level == 2 and text:
            self.current_section = text
            self._ensure_section_key()

        # 查找变量（无论是不是标题，标题里也可能有变量）
        self._find_jinja_tags(text, location="普通段落")

    def _process_table(self, tbl_node):
        # 表格里的内容归属于当前已经锁定的 section
        for p_node in tbl_node.findall('.//w:p', NS):
            text = self._get_node_text(p_node)
            self._find_jinja_tags(text, location="表格单元格")

    def _ensure_section_key(self):
        """确保字典中有当前章节的key"""
        if self.current_section not in self.report_data:
            self.report_data[self.current_section] = []

    def _get_p_style_info(self, p_node):
        """获取段落的样式ID和大纲级别"""
        style_id = None
        outline_lvl = None
        
        pPr = p_node.find('w:pPr', NS)
        if pPr is not None:
            pStyle = pPr.find('w:pStyle', NS)
            if pStyle is not None:
                style_id = pStyle.attrib.get(f"{{{NS['w']}}}val")
            
            outline_element = pPr.find('w:outlineLvl', NS)
            if outline_element is not None:
                outline_lvl = outline_element.attrib.get(f"{{{NS['w']}}}val")
        
        return style_id, outline_lvl

    def _determine_heading_level(self, style_id, outline_lvl):
        """
        判断标题等级。
        返回: 
            1: 一级标题
            2: 二级标题
            None/99: 其他标题或正文
        """
        # 1. 优先使用 outlineLvl (Word内部标准)
        # outlineLvl="0" -> Heading 1
        # outlineLvl="1" -> Heading 2
        if outline_lvl is not None:
            lvl = int(outline_lvl)
            if lvl == 0: return 1
            if lvl == 1: return 2
            return 99 # 3级及以上，不作为切分依据

        # 2. 依据样式ID名称模糊匹配 (容错处理)
        if style_id:
            sid = str(style_id).lower()
            
            # 匹配纯数字ID "1", "2"
            if sid == '1': return 1
            if sid == '2': return 2
            
            # 匹配 Heading 1, Biaoti 1
            if 'heading' in sid or 'biaoti' in sid or 'title' in sid:
                if '1' in sid: return 1
                if '2' in sid: return 2
        
        return None

    def _get_node_text(self, element):
        text_parts = []
        for t in element.findall('.//w:t', NS):
            if t.text: text_parts.append(t.text)
        return "".join(text_parts)

    def _find_jinja_tags(self, text, location):
        if not text: return
        self._ensure_section_key()

        # 匹配 {{ }}
        for v in re.findall(r'(\{\{.*?\}\})', text):
            self.report_data[self.current_section].append({'type': 'Variable', 'content': v, 'location': location})
        # 匹配 {% %}
        for b in re.findall(r'(\{%.*?%\})', text):
            self.report_data[self.current_section].append({'type': 'Block', 'content': b, 'location': location})

    def print_report(self):
        print("\n" + "═"*80)
        print(f"📄 模板变量扫描报告 (按一级/二级标题归类): {os.path.basename(self.filepath)}")
        print("═"*80)

        total_vars = sum(len(items) for items in self.report_data.values())
        if total_vars == 0:
            print("⚠️ 未检测到 Jinja2 标签。")
            return

        for section_name, items in self.report_data.items():
            if not items: continue 
                
            print(f"\n📂 章节: \033[1;33m{section_name}\033[0m") 
            print("-" * 80)
            print(f"{'位置':<12} | {'类型':<10} | {'变量/代码内容'}")
            print("-" * 80)
            
            for item in items:
                loc_show = f"\033[96m{item['location']}\033[0m" if item['location'] == "表格单元格" else item['location']
                code_color = "\033[93m" if item['type'] == 'Block' else "\033[92m"
                print(f"{loc_show:<20} | {item['type']:<10} | {code_color}{item['content']}\033[0m")
            print("")

        print("═"*80)
        print(f"✅ 扫描结束，共发现 {total_vars} 个标签点。")

if __name__ == "__main__":
    validator = TemplateSectionValidator(TEMPLATE_PATH)
    if validator.read_docx():
        validator.parse()
        validator.print_report()