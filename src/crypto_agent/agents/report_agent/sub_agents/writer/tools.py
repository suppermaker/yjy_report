import logging
import json
from typing import List, Dict, Any, Union
# 导入提示词模块
from ...rag.prompts import prompt as prompt_module

logger = logging.getLogger(__name__)

def find_prompts_for_chapter(chapter_id: str) -> List[str]:
    """
    根据章节ID在 prompt.py 中查找匹配的提示词内容。
    按变量名排序，确保 table1 在 table2 之前执行。
    """
    # 将 4.1.1.1 转换为 4_1_1_1
    prefix = f"prompt_{chapter_id.replace('.', '_')}"
    
    found_prompts_with_name = []
    
    # 遍历 prompt_module 中的所有变量
    for var_name in dir(prompt_module):
        if var_name.startswith(prefix):
            prompt_content = getattr(prompt_module, var_name)
            if isinstance(prompt_content, str):
                # 存入元组 (变量名, 内容) 以便排序
                found_prompts_with_name.append((var_name, prompt_content))
    
    if not found_prompts_with_name:
        # logger.warning(f"未在 prompt.py 中找到章节 {chapter_id} (前缀 {prefix}) 的对应提示词")
        return []

    # 按变量名排序 (table1, table2, table3...)
    found_prompts_with_name.sort(key=lambda x: x[0])
    
    # 只返回内容列表
    return [item[1] for item in found_prompts_with_name]

def format_user_context(key_info: Union[Dict, Any]) -> str:
    """
    将系统关键信息对象转换为字符串上下文，供 Prompt 使用。
    """
    try:
        # 如果是 Pydantic 模型，转 dict
        if hasattr(key_info, "dict"):
            data = key_info.dict()
        elif hasattr(key_info, "model_dump"): # Pydantic v2
            data = key_info.model_dump()
        else:
            data = key_info
            
        return json.dumps(data, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error(f"格式化上下文失败: {e}")
        return str(key_info)

def parse_llm_json_output(content: str) -> Dict[str, Any]:
    """
    清洗并解析 LLM 返回的 JSON 字符串。
    处理 Markdown 代码块 (```json ... ```)
    """
    # 1. 去除 Markdown 标记
    cleaned = content.replace("```json", "").replace("```", "").strip()
    
    # 2. 尝试解析
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        logger.error(f"无法解析 LLM 返回的 JSON: {content[:50]}...")
        # 如果解析失败，为了流程不中断，返回原始文本封装
        return {"raw_text_fallback": content, "parsing_error": True}