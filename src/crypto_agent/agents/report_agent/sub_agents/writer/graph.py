import os
import logging
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage

from ...state import ReportState
from . import tools 

logger = logging.getLogger(__name__)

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
        return {"generated_content": {}}

    # 2. 准备用户上下文
    key_info = state.get("key_info", {})
    # 兼容处理 validated_data
    #real_info = key_info.get("validated_data", key_info)
    user_context_str = f"""
    【用户上传的系统关键信息】
    {tools.format_user_context(key_info)}
    
    请根据上述信息，严格按照 System Prompt 的要求生成 JSON 数据。
    """
    
    print(f"接收写作任务: 共 {len(plan)} 个章节")
    
    generated_content_map = {}
    
    # 3. 严格按照 Plan 进行生成
    for item in plan:
        chap_id = item["id"]
        # chap_title = item["title"] # 暂时不用标题，主要用ID找Prompt
        
        # A. 查找 Prompt
        prompts = tools.find_prompts_for_chapter(chap_id)
        
        if not prompts:
            # 如果没有 Prompt，就不生成该章节，或者生成空
            # print(f"跳过 {chap_id}: 无提示词")
            continue
            
        chapter_content_data = {}
        
        # B. 逐个 Prompt 生成
        for p_content in prompts:
            messages = [
                SystemMessage(content=p_content),
                HumanMessage(content=user_context_str)
            ]
            
            try:
                print(f"[Writer] 生成 {chap_id} ...")
                response = llm.invoke(messages,config={"callbacks":[]})
                
                # C. 清洗数据
                parsed_data = tools.parse_llm_json_output(response.content)
                
                # 合并数据
                if isinstance(parsed_data, dict):
                    chapter_content_data.update(parsed_data)
                else:
                    # 万一解析失败返回了 raw_text_fallback，也存进去
                    chapter_content_data["raw_content"] = parsed_data
                    
            except Exception as e:
                logger.error(f"生成 {chap_id} 错误: {e}")
        
        # 4. 存入 Map
        # if chapter_content_data:
        #     generated_content_map[chap_id] = chapter_content_data
        if chapter_content_data:
            generated_content_map.update(chapter_content_data)
    generated_content=generated_content_map
    print("=====================================")
    print(generated_content)
    return {"generated_content": generated_content_map}

# --- 构建图 ---
workflow = StateGraph(ReportState)
workflow.add_node("writing", node_write)
workflow.set_entry_point("writing")
workflow.add_edge("writing", END)

agent = workflow.compile()