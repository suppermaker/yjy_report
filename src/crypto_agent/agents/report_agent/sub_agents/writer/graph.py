import os
import json
import logging
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain_core.runnables import RunnableConfig

from ...state import ReportState
from ...rag.prompts.schema import get_schema
from ...rag.prompts import prompt as prompt_lib 
from ..planner import tools as planner_tools
from . import tools as writer_tools

llm = ChatOpenAI(
    model="qwen-max",
    temperature=0.1,
    api_key=os.getenv("QWEN_API_KEY"),
    base_url=os.getenv("QWEN_BASE_URL")
)

# 定义关键节点：{ 章节ID : 显示的阶段名称 }
MILESTONE_CONFIG = {
    "appendix_a_8": "附录 A 物理/网络/管理等详情 生成完毕",
    "section_4_2_4_2": "第四章 单元测评 生成完毕",
    "section_5_2": "第五章 整体测评 生成完毕",
    "section_6": "第六章 风险分析 生成完毕",
    "section_7": "第七章 评估结论 生成完毕",
    "section_1_4": "第一章 测评项目概述 生成完毕",
    "section_2_7": "第二章 被测系统情况 生成完毕",
    "section_3_3_2_1": "第三章 测评范围与方法 生成完毕",
    "front_suggestions_4_8": "前置摘要与建议 生成完毕"
}

# --- 节点 1: 初始化节点 (只执行一次) ---
def node_init_writer(state: ReportState, config: RunnableConfig) -> dict:
    thread_id = config.get("configurable", {}).get("thread_id", "default_user")
    print(f"\n[Agent 3: Writer] 初始化...")

    # 1. 路径初始化 (如果已有路径则复用)
    data_path = state.get("generated_data_path")
    if not data_path:
        data_path = writer_tools.generate_unique_data_path(thread_id)
    
    # 初始化索引，如果不存在则设为0 (支持断点续传)
    current_idx = state.get("writer_chapter_index", 0)

    # 发送一条消息告诉用户开始了
    return {
        "generated_data_path": data_path,
        "writer_chapter_index": current_idx,
        "messages": [AIMessage(content="\n**开始生成报告内容**...\n")] 
    }

# --- 节点 2: 生成单个章节 (循环执行) ---
def node_write_chapter(state: ReportState, config: RunnableConfig) -> dict:
    """每次只生成一个章节，然后返回状态"""
    
    current_idx = state.get("writer_chapter_index", 0)
    plan = state.get("report_plan", [])
    data_path = state.get("generated_data_path")
    # full_info = state.get("key_info", {})

    # 安全检查
    if current_idx >= len(plan):
        return {}

    chapter = plan[current_idx]
    chap_id = chapter["id"]
    chap_title = chapter.get("title", chap_id)
    
    print(f"--> [Writer] 正在生成: {chap_id} ({current_idx + 1}/{len(plan)})")

    # 1. 读取现有数据
    all_data = {}
    if os.path.exists(data_path):
        try:
            with open(data_path, 'r', encoding='utf-8') as f:
                all_data = json.load(f)
        except: pass

    # 2. 准备上下文 
    schema = get_schema(chap_id)
    
    # 如果该章节没有 prompt，直接跳过
    if not schema.prompts:
        return {
            "writer_chapter_index": current_idx + 1
        }

    # 2.1 注入基本信息
    sliced_info = planner_tools.slice_key_info(state, chap_id)
    context = f"【基本信息】\n{json.dumps(sliced_info, ensure_ascii=False)}\n"

    print("使用的信息==============================================")
    print(context)
    
    # 2.2 注入前序章节依赖数据
    if schema.dep_chapters:
        dep_msg = writer_tools.format_dependency_context(all_data, schema.dep_chapters)
        if not dep_msg and schema.dep_chapters:
            print(f"    [Warn] {chap_id} 缺少依赖数据，生成可能受影响")
        context += dep_msg

    # 3. 执行 LLM 生成
    chap_result = {}
    try:
        for p_name in schema.prompts:
            prompt_tpl = getattr(prompt_lib, p_name, None)
            if not prompt_tpl: continue
            
            strict_instruction = prompt_tpl + "\n\n【重要指令】\n1. 请直接输出 JSON 字符串，不要包含任何 Markdown 标记（如 ```json）。\n2. 不要输出任何解释、分析或思考过程。\n3. 确保 JSON 格式合法。"
            
            res = llm.invoke([
                SystemMessage(content=strict_instruction),
                HumanMessage(content=context)
            ],
                config={"callbacks": []}
            )
            print("==================生成的内容")
            print(res.content)
            
            data = writer_tools.parse_llm_json(res.content)
            if isinstance(data, dict) and data:
                chap_result.update(data)
            else:
                print(f"    [Error] {p_name} 解析结果为空")
    except Exception as e:
        print(f"    [Error] 生成异常: {e}")

    # 4. 写入磁盘 
    if chap_result:
        all_data[chap_id] = chap_result
        with open(data_path, 'w', encoding='utf-8') as f:
            json.dump(all_data, f, ensure_ascii=False, indent=2)
        print(f"==================已经生成章节: {chap_id}")

    # 5. 构造反馈消息
    # 检查当前生成的章节ID 是否在配置字典中
    milestone_text = MILESTONE_CONFIG.get(chap_id)
    
    # 判断是否为最后一个文件
    is_last_chapter = (current_idx == len(plan) - 1)
    
    next_state = {
        "writer_chapter_index": current_idx + 1
    }

    # 只有命中配置节点 OR 是最后一小节时，才生成消息
    if milestone_text or is_last_chapter:
        
        # 兜底：如果是最后一张但没配文案
        if is_last_chapter and not milestone_text:
            milestone_text = "所有章节内容生成完毕"

        # 格式：**进度更新 (当前/总数)** 阶段名称
        progress_msg = f"\n**进度更新 ({current_idx + 1}/{len(plan)})**        {milestone_text}"
        
        next_state["messages"] = [AIMessage(content=progress_msg)]
    
    # 非配置节点，只返回 index 更新，不返回 messages
    return next_state


# --- 路由逻辑 ---
def route_check_loop(state: ReportState):
    current_idx = state.get("writer_chapter_index", 0)
    plan = state.get("report_plan", [])
    
    if current_idx < len(plan):
        return "write_chapter"
    else:
        return END

# --- 构建图 ---
workflow = StateGraph(ReportState)

workflow.add_node("init_writer", node_init_writer)
workflow.add_node("write_chapter", node_write_chapter)

workflow.set_entry_point("init_writer")

workflow.add_edge("init_writer", "write_chapter")

# 添加条件边：如果还有章节没写完，继续 write_chapter；否则结束
workflow.add_conditional_edges(
    "write_chapter",
    route_check_loop,
    {
        "write_chapter": "write_chapter",
        END: END
    }
)

agent = workflow.compile()