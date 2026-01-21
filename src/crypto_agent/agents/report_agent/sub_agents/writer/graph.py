import os
import logging
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage

from ...state import ReportState
from ...memory import ConsistencyMemory
from . import tools 

logger = logging.getLogger(__name__)

# 初始化 LLM
llm = ChatOpenAI(
    model="qwen3-max",
    temperature=0.1, 
    api_key=os.getenv("QWEN_API_KEY"),
    base_url=os.getenv("QWEN_BASE_URL"),
)

def node_write(state: ReportState) -> dict:
    print("\n[Agent 3: Writer] 开始撰写内容...")
    
    # 1. 获取前序节点传来的 Plan
    plan = state.get("report_plan", [])
    if not plan:
        print("计划为空，跳过写作")
        # 返回空消息以保持静默
        return {"generated_content": {}, "consistency_memory": {}, "messages": [AIMessage(content=" ")]}

    # 2. 初始化一致性记忆（使用独立模块）
    memory = ConsistencyMemory.from_dict(state.get("consistency_memory", {}))
    
    # 3. 准备用户上下文
    key_info = state.get("key_info", {})
    base_user_context = f"""
    【用户上传的系统关键信息】
    {tools.format_user_context(key_info)}
    """
    
    print(f"接收写作任务: 共 {len(plan)} 个章节")
    
    generated_content_map = {}
    
    # 4. 严格按照 Plan 进行生成
    for item in plan:
        chap_id = item["id"]
        
        # A. 查找 Prompt (tools.py 会按顺序返回 [table1, table2, ...])
        prompts = tools.find_prompts_for_chapter(chap_id)
        
        if not prompts:
            continue
            
        # 用于暂存当前章节下所有 Prompt 生成的数据
        chapter_content_data = {}
        
        # B. 获取当前的一致性记忆上下文
        memory_context = memory.get_context()
        
        # C. 构建完整的用户消息（包含记忆约束）
        if memory_context:
            user_context_str = f"""
            {base_user_context}
            
            {memory_context}
            
            请根据上述信息，严格按照 System Prompt 的要求生成 JSON 数据。
            """
        else:
            user_context_str = f"""
            {base_user_context}
            
            请根据上述信息，严格按照 System Prompt 的要求生成 JSON 数据。
            """
        
        # D. 逐个 Prompt 生成
        for idx, p_content in enumerate(prompts):
            messages = [
                SystemMessage(content=p_content),
                HumanMessage(content=user_context_str)
            ]
            
            try:
                # 打印日志标识进度
                suffix = f"(Part {idx+1})" if len(prompts) > 1 else ""
                print(f"[Writer] 生成 {chap_id} {suffix} ...")
                
                # 调用 LLM
                response = llm.invoke(messages, config={"callbacks": []})
                
                # E. 清洗数据
                parsed_data = tools.parse_llm_json_output(response.content)
                
                # 聚合逻辑
                if isinstance(parsed_data, dict):
                    chapter_content_data.update(parsed_data)
                else:
                    # 如果不是字典（解析失败），存入 raw_content 防止丢失
                    error_key = f"raw_content_{idx}"
                    chapter_content_data[error_key] = parsed_data
                    
            except Exception as e:
                logger.error(f"生成 {chap_id} (Part {idx+1}) 错误: {e}")
        
        # F. 存入 Map 并更新记忆
        if chapter_content_data:
            generated_content_map.update(chapter_content_data)
            
            # G. 使用 ConsistencyMemory 提取并存储结论
            memory.add(chap_id, chapter_content_data)
    
    generated_content = generated_content_map
    print("=====================================")
    print(generated_content)
    
    # 返回生成内容和更新后的一致性记忆
    return {
        "generated_content": generated_content_map,
        "consistency_memory": memory.to_dict()
    }

# --- 构建图---
workflow = StateGraph(ReportState)
workflow.add_node("writing", node_write)
workflow.set_entry_point("writing")
workflow.add_edge("writing", END)

agent = workflow.compile()
