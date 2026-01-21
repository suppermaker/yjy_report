from typing import Dict, List
# 引用配置层
from ...rag.prompts.schema import get_schema
from ...rag.prompts.config import REPORT_STRUCTURE

def slice_key_info(full_info: Dict, chapter_id: str) -> Dict:
    """根据 Schema 配置，只提取当前章节需要的 KeyInfo 字段"""
    schema = get_schema(chapter_id)
    filter_keys = schema.key_info_filter
    
    # None 代表全部需要
    if filter_keys is None: return full_info
    # 空列表代表不需要任何信息 (纯依赖前序章节)
    if len(filter_keys) == 0: return {}
        
    sliced = {}
    for k in filter_keys:
        if k in full_info:
            sliced[k] = full_info[k]
    return sliced

def get_report_plan():
    """返回静态执行计划"""
    return REPORT_STRUCTURE