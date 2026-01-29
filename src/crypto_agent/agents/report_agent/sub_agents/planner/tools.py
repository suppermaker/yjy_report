from typing import Dict, List
# 引用配置层
from ...rag.prompts.schema import get_schema
from ...rag.prompts.config import REPORT_STRUCTURE


def slice_key_info(state: Dict, chapter_id: str) -> Dict:
    """从 key_info_chapter 中获取当前章节已归类的字段"""

    key_info_chapter = state.get("key_info_chapter", {})

    # 直接根据章节 ID 获取对应的字段集
    sliced = key_info_chapter.get(chapter_id, {})
    
    return sliced

def get_report_plan():
    """返回静态执行计划"""
    return REPORT_STRUCTURE