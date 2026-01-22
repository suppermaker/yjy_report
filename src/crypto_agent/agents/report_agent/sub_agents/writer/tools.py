import json
import os
import datetime
import random
from typing import Dict, List


def generate_unique_data_path(thread_id: str) -> str:
    """生成唯一路径并预创建文件"""

    # 1. 获取当前脚本所在目录 (writer 目录)
    current_dir = os.path.dirname(os.path.abspath(__file__))
    base_dir = os.path.join(current_dir, "output")

    # 2. 确保目录存在
    os.makedirs(base_dir, exist_ok=True)

    # 4. 构造文件名
    filename = f"data_{thread_id}.json"
    path = os.path.join(base_dir, filename)
    
    # 5. 如果文件不存在，初始化为空 JSON
    if not os.path.exists(path):
        with open(path, 'w', encoding='utf-8') as f:
            json.dump({}, f)
            
    return path

def format_dependency_context(generated_data: Dict, dependency_ids: List[str]) -> str:
    """
    直接注入原始 JSON 数据，让 LLM 直接阅读结构化数据
    """
    context_str = ""
    
    for dep_id in dependency_ids:
        # 1. 获取该章节数据
        chapter_data = generated_data.get(dep_id, {})
        if not chapter_data:
            print(f"    [Warn] 依赖数据为空: {dep_id}")
            continue
            
        # 2. 直接序列化为 JSON 字符串
        # ensure_ascii=False 保证中文可读
        # indent=2 保证结构清晰
        json_str = json.dumps(chapter_data, ensure_ascii=False, indent=2)
        
        # 3. 拼接到 Context
        context_str += f"\n【参考数据：{dep_id}】\n"
        context_str += f"```json\n{json_str}\n```\n"
        
    return context_str

def parse_llm_json(content: str):
    """JSON 提取器"""
    import re
    content = content.strip()
    match = re.search(r"```json\s*(.*?)\s*```", content, re.DOTALL)
    if match:
        content = match.group(1)
    
    start = content.find('{')
    end = content.rfind('}')
    if start != -1 and end != -1:
        content = content[start : end+1]

    try:
        return json.loads(content)
    except Exception:
        return {}

