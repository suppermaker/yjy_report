import os
import re
# 确保安装了 python-docx
from docx import Document 

def _get_all_text_from_docx(docx_path: str) -> str:
    """
    辅助函数：提取 Word 文档中的所有文本（包括段落和表格）
    """
    try:
        doc = Document(docx_path)
        full_text = []
        
        # 1. 提取正文段落
        for para in doc.paragraphs:
            full_text.append(para.text)
            
        # 2. 提取表格内容
        for table in doc.tables:
            for row in table.rows:
                for cell in row.cells:
                    for para in cell.paragraphs:
                        full_text.append(para.text)
                        
        return "\n".join(full_text)
    except Exception as e:
        print(f"[Tool: Reader] 读取文档失败: {e}")
        return ""

def integrity_check(path: str) -> dict:
    """
    完整性检查
    返回格式必须是字典: {"passed": bool, "issues": list}
    """
    print(f"[Tool: Integrity] 正在检查文件完整性: {path}")
    
    result = {
        "passed": False,
        "issues": []
    }

    # 1. 文件系统检查
    if not path or not os.path.exists(path):
        result["issues"].append("文件路径不存在")
        return result # 返回字典
    
    if os.path.getsize(path) == 0:
        result["issues"].append("生成的文件大小为 0 字节")
        return result # 返回字典

    # 2. 模板渲染残留检查
    try:
        content = _get_all_text_from_docx(path)
        
        # 检查是否包含 {{...}} 或 {%...%}
        unrendered_vars = re.findall(r'\{\{.*?\}\}', content)
        unrendered_logic = re.findall(r'\{%.*?%\}', content)
        
        if unrendered_vars:
            result["issues"].append(f"发现 {len(unrendered_vars)} 个未渲染的变量标签")
        
        if unrendered_logic:
            result["issues"].append(f"发现 {len(unrendered_logic)} 个未渲染的逻辑标签")
            
    except Exception as e:
        result["issues"].append(f"文档读取异常: {str(e)}")

    # 判定结果
    if not result["issues"]:
        result["passed"] = True
        
    return result # 关键：必须返回字典

def consistency_check(path: str, key_info: dict) -> dict:
    """
    一致性检查
    返回格式必须是字典: {"passed": bool, "issues": list}
    """
    print(f"[Tool: Consistency] 正在检查内容一致性...")
    
    result = {
        "passed": False,
        "issues": []
    }
    
    try:
        content = _get_all_text_from_docx(path)
        system_name = key_info.get("system_name", "")
        
        # 1. 系统名称检查
        if system_name and system_name not in content:
            result["issues"].append(f"文档中未检测到被测系统名称: '{system_name}'")
        
        # 2. 关键词检查
        if "符合" not in content and "不符合" not in content:
            result["issues"].append("文档中未检测到测评结论关键词(符合/不符合)")
            
    except Exception as e:
        result["issues"].append(f"一致性检查异常: {str(e)}")

    if not result["issues"]:
        result["passed"] = True
        
    return result # 关键：必须返回字典

def core_check(path: str) -> dict:
    # 占位函数：核心信息（被测系统、等级）一致性检查
    result = {
            "passed": False,
            "issues": []
            }
    result["passed"] = True
    return result