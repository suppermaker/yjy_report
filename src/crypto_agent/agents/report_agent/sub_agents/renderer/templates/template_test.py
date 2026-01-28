import zipfile
import re
import os

# ================= 配置区域 =================
# 配置你的 docx 路径
# TEMPLATE_PATH = "./report_template.docx"
TEMPLATE_PATH = "./report_template_no_system_info.docx"
# 搜索关键词列表 (可以是多个)
SEARCH_TERMS = [
    # "var_0_context_1",
    # "var_0_context_2",
    # "var_0_table_2",
    "var_0_context_3_1",
    "var_0_context_3_2",
    "var_0_context_3_3",
    "var_0_context_3_4",
    "var_0_context_3_5",
    "var_0_context_3_6",
    "var_0_context_3_7",
    "var_0_context_3_8",
    "var_0_context_3_9",
    "var_0_context_3_10",
    # "var_0_context_4_1",
    # "var_0_context_4_2",
    # "var_0_context_4_3",
    # "var_0_context_4_4",
    # "var_0_context_4_5",
    # "var_0_context_4_6",
    # "var_0_context_4_7",
    # "var_0_context_4_8",
    # "var_1_1_context_1",
    # "var_1_3_1_table_1",
    # "var_1_3_2_context_1",
    # "var_1_3_3_context_1",
    # "var_1_3_4_context_1",
    # "var_1_3_5_context_1",
    # "var_2_1_context_1",
    # "var_2_2_images",
    # "var_2_2_context_1",
    # "var_2_2_images",
    # "var_2_3_1_context_1",
    # "var_2_3_2_context_1",
    # "var_2_3_4_context_1",
    # "var_2_4_1_table_1",
    # "var_2_4_2_table_1",
    # "var_2_4_3_table_1",
    # "var_2_4_4_table_1",
    # "var_2_4_5_table_1",
    # "var_2_4_6_table_1",
    # "var_2_4_7_table_1",
    # "var_2_4_8_table_1",
    # "var_2_4_9_table_1",
    # "var_2_4_10_table_1",
    # "var_2_5_table_1",
    # "var_2_7_context_1",
    # "var_3_1_2_context_1",
    # "var_3_1_3_table_1",
    # "var_3_2_2_table_1",
    # "var_3_2_3_images",
    # "var_3_2_3_context_1",
    # "var_3_3_2_1_table_1",
    # "var_3_3_2_1_table_2",
    # "var_3_3_2_1_table_3",
    # "var_3_3_2_1_table_4",
	# "var_4_1_1_1_table_1",
	# "var_4_1_2_1_table_1",
	# "var_4_1_3_1_table_1",
	# "var_4_1_4_1_table_1",
	# "var_4_1_4_1_table_2",
	# "var_4_1_4_1_table_3",
	# "var_4_1_4_1_table_4",
	# "var_4_2_1_1_table_1",
	# "var_4_2_2_1_table_1",
	# "var_4_2_3_1_table_1",
    # "var_4_2_4_1_table_1",
    # "var_A_1_table_1",
    # "var_A_1_images",
    # "var_A_2_table_1",
    # "var_A_2_images",
    # "var_A_3_table_1",
    # "var_A_3_images",
    # "var_A_4_table_1",
    # "var_A_4_images",
    # "var_A_5_table_1",
    # "var_A_5_images",
    # "var_A_6_table_1",
    # "var_A_6_images",
    # "var_A_7_table_1",
    # "var_A_7_images",
    # "var_A_8_table_1",
    # "var_A_8_images",
    # "var_5_1_table_1",
    # "var_5_2_table_1",
    # "var_6_content_1",
    # "var_6_table_1",
    # "var_7_content_1",
    # "var_B_1_table_1",
    # "var_B_2_table_1",
    # "var_B_2_table_2",
    # "var_B_2_1.images",
    # "var_B_2_table_2",
    # "var_B_3_table_1",
    # "var_B_3_table_2",
    # "var_B_3_table_3",
    # "var_B_3_table_4",
    # "var_B_4_table_1",
    # "var_B_4_1_images",
    # "var_B_5_table_1",
]
# ===========================================

def get_clean_text(line):
    """提取 XML 标签中的纯文本"""
    return re.sub(r'<.*?>', '', line)

def is_relevant_line(line, keywords):
    """
    判断一行 XML 是否需要打印。
    保留：文本节点、Jinja2语法、关键词、拼写检查标记、行/单元格结构
    """
    # 1. 包含关键词
    for k in keywords:
        if k in line: return True, "🔥 [关键词] "
    
    # 2. 包含 Jinja2 语法
    if "{%" in line or "{{" in line or "%}" in line or "}}" in line:
        return True, "⚡ [模板语法] "
        
    # 3. 拼写检查 (最容易导致标签断裂的罪魁祸首)
    if "w:proofErr" in line:
        return True, "🔴 [拼写检查] "
        
    # 4. 文本内容
    if "<w:t>" in line or "<w:t " in line:
        return True, "📄 [文本内容] "
    
    # 5. 表格结构 (仅为了上下文，方便看出来是换行了还是换单元格了)
    if "<w:tr>" in line or "<w:tr " in line:
        return True, "➡️ [新表格行] "
    if "<w:tc>" in line or "<w:tc " in line:
        return True, "🔳 [新单元格] "
        
    return False, ""

def dump_raw_table_xml(docx_path, keywords):
    if not os.path.exists(docx_path):
        print(f"❌ 文件不存在: {docx_path}")
        return

    print(f"📂 读取文件: {docx_path}")
    print(f"🔎 搜索关键词: {keywords}")
    
    try:
        with zipfile.ZipFile(docx_path, 'r') as z:
            xml = z.read('word/document.xml').decode('utf-8')
    except Exception as e:
        print(f"❌ 读取 XML 失败: {e}")
        return

    # 用于记录已经打印过的表格位置，避免多个关键词在同一表格时重复打印
    processed_ranges = set()
    found_any = False

    for keyword in keywords:
        # 定位关键词
        keyword_index = xml.find(keyword)
        if keyword_index == -1:
            print(f"\n⚠️  未找到关键词: '{keyword}' (跳过)")
            continue

        found_any = True
        
        # 定位表格边界
        table_start = xml.rfind("<w:tbl>", 0, keyword_index)
        if table_start == -1:
            table_start = xml.rfind("<w:tbl ", 0, keyword_index) # 尝试带属性的标签
            
        table_end_tag = "</w:tbl>"
        table_end = xml.find(table_end_tag, keyword_index)

        if table_start == -1 or table_end == -1:
            print(f"\n❌ 关键词 '{keyword}' 找到了，但无法定位其所属的表格范围。")
            continue
        
        # 确定表格的唯一标识 (起始位置)
        table_range = (table_start, table_end)
        
        # 如果这个表格已经处理过，就跳过
        if table_range in processed_ranges:
            continue
        
        processed_ranges.add(table_range)

        # 提取并格式化
        raw_table_xml = xml[table_start : table_end + len(table_end_tag)]
        # 简单格式化：把粘连的标签换行
        formatted_lines = raw_table_xml.replace("><", ">\n<").split("\n")

        print("\n" + "=" * 60)
        print(f"🎯 发现包含关键词 '{keyword}' 的表格")
        print("   (已过滤掉无关样式代码，仅显示结构、文本和逻辑)")
        print("=" * 60)

        for line in formatted_lines:
            should_print, prefix = is_relevant_line(line, keywords)
            
            if should_print:
                # 提取纯文本方便阅读
                content_display = line.strip()
                if "w:t" in line:
                    text_only = get_clean_text(line)
                    if text_only:
                        content_display += f"  <-- 内容: '{text_only}'"

                print(f"{prefix:<12} {content_display}")

        print("=" * 60)

    if not found_any:
        print("\n❌ 所有关键词均未在文档中找到。")

if __name__ == "__main__":
    dump_raw_table_xml(TEMPLATE_PATH, SEARCH_TERMS)