import zipfile
import re
import os

# 配置你的路径
TEMPLATE_PATH = "./report_template_A1_4.docx"
# 搜索关键词（只要是那个表格里有的词就行）
SEARCH_TERM = "var_4_1_2_1_table_1"

def dump_raw_table_xml(docx_path, keyword):
    if not os.path.exists(docx_path):
        print(f"❌ 文件不存在: {docx_path}")
        return

    print(f"📂 读取文件: {docx_path}")
    print(f"🔎 定位关键词: '{keyword}'")
    print("-" * 50)

    try:
        # 1. 直接读取 document.xml 纯文本
        with zipfile.ZipFile(docx_path, 'r') as z:
            xml = z.read('word/document.xml').decode('utf-8')

        # 2. 定位关键词位置
        keyword_index = xml.find(keyword)
        if keyword_index == -1:
            print("❌ 全文未找到关键词，请检查拼写。")
            return

        # 3. 向前搜索找到表格开始标签 <w:tbl>
        # rfind 找最后一个出现的
        table_start = xml.rfind("<w:tbl>", 0, keyword_index)
        if table_start == -1:
            # 尝试找带属性的开始标签
            table_start = xml.rfind("<w:tbl ", 0, keyword_index)
        
        # 4. 向后搜索找到表格结束标签 </w:tbl>
        table_end = xml.find("</w:tbl>", keyword_index)
        
        if table_start == -1 or table_end == -1:
            print("❌ 找到了关键词，但没法确定它属于哪个表格（找不到 tbl 标签）。")
            return

        # 5. 提取整个表格的 XML
        # 加 8 是为了包含 </w:tbl>
        raw_table_xml = xml[table_start : table_end + 8]

        # 6. 格式化打印 (简单粗暴的换行，不依赖解析库)
        # 把 >< 替换成 >\n< 让人眼能看懂
        formatted_lines = raw_table_xml.replace("><", ">\n<").split("\n")

        print("👇 下面是该表格的完整 XML 结构 (重点看带 🔥 的行):")
        print("=" * 50)

        for line in formatted_lines:
            # 标记重点关注的内容
            prefix = "   "
            
            # 如果包含文本内容 <w:t>
            if "<w:t>" in line or "<w:t " in line:
                # 提取出文字方便阅读
                text_content = re.sub(r'<.*?>', '', line)
                if text_content.strip():
                    prefix = f"📄 [{text_content}] "
            
            # 如果是拼写检查标记 (罪魁祸首)
            if "w:proofErr" in line:
                prefix = "🔴 [拼写检查] "
            
            # 如果包含你的关键词
            if keyword in line or "for " in line or "endfor" in line or "{%" in line:
                prefix = "🔥 [关键代码] "

            # 打印
            print(f"{prefix:<15} {line}")

        print("=" * 50)

    except Exception as e:
        print(f"程序崩溃: {e}")

if __name__ == "__main__":
    dump_raw_table_xml(TEMPLATE_PATH, SEARCH_TERM)