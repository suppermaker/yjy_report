from typing import List, Dict
from ...rag.prompts.chapter import chapters

def flatten_chapters(chapter_struct: dict, parent_title: str = "") -> List[Dict]:
    """
    递归遍历章节结构，提取所有叶子节点。
    """
    plan_list = []
    
    # 按 key 排序，保证 4.1 在 4.2 之前
    sorted_keys = sorted(chapter_struct.keys(), key=lambda x: x)
    
    for chap_id in sorted_keys:
        content = chapter_struct[chap_id]
        
        # 假设 content 中可能包含 'title' 字段，如果没有则用 ID 代替
        current_title = content.get("title", f"章节 {chap_id}")
        if parent_title:
            full_title = f"{parent_title} > {current_title}"
        else:
            full_title = current_title
            
        subchapters = content.get("subchapters", {})
        
        if not subchapters:
            # 叶子节点 -> 加入生成计划
            plan_list.append({
                "id": chap_id,
                "title": current_title, 
                "status": "pending"
            })
        else:
            # 非叶子节点 -> 递归
            sub_plan = flatten_chapters(subchapters, full_title)
            plan_list.extend(sub_plan)
            
    return plan_list

def generate_full_report_plan() -> List[Dict]:
    """
    自动读取 chapter.py 中的所有章节，生成规划
    """
    print(f"[Planner Tool] 正在解析 chapter.py 结构...")
    
    if not chapters:
        print("chapter.py 为空")
        return []
        
    full_plan = []
    
    # 遍历最顶层 (如 "1", "2", "3", "4")
    sorted_roots = sorted(chapters.keys(), key=lambda x: x)
    
    for root_id in sorted_roots:
        root_content = chapters[root_id]
        # 如果顶层本身就是叶子（比如 "摘要"），或者包含 subchapters
        # 统一调用 flatten_chapters 处理
        # 构造一个临时的 dict 传入，以便复用逻辑
        temp_struct = {root_id: root_content}
        
        chapter_plan = flatten_chapters(temp_struct)
        full_plan.extend(chapter_plan)
    
    return full_plan