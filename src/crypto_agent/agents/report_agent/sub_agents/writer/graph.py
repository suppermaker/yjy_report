import os
import json
import logging
from langgraph.graph import StateGraph, END
from langchain_openai import ChatOpenAI
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from ...state import ReportState
from ...rag.prompts.schema import get_schema
from ...rag.prompts import prompt as prompt_lib 
from ..planner import tools as planner_tools
from . import tools as writer_tools
from ...memory import ConsistencyMemory

llm = ChatOpenAI(
    model="qwen-max",
    temperature=0.1,
    api_key=os.getenv("QWEN_API_KEY"),
    base_url=os.getenv("QWEN_BASE_URL")
)

def node_write(state: ReportState, config:RunnableConfig) -> dict:
    # 获取会话ID
    thread_id = config.get("configurable", {}).get("thread_id", "default_user")
    print(f"\n======== [Vision Node] Thread: {thread_id} ========")

    # 1. 路径初始化
    data_path = state.get("generated_data_path")

    if not data_path:
        data_path = writer_tools.generate_unique_data_path(thread_id)
        print(f"\n[Agent 3: Writer] 初始化存储路径: {data_path}")
    else:
        print(f"\n[Agent 3: Writer] 沿用已有路径: {data_path}")
    
    # 2. 读取数据
    all_data = {}
    if os.path.exists(data_path):
        try:
            with open(data_path, 'r', encoding='utf-8') as f:
                all_data = json.load(f)
        except: pass
        
    plan = state.get("report_plan", [])
    full_info = state.get("key_info", {})
    
    # 3. 初始化一致性记忆（支持恢复历史记忆）
    # memory_data = state.get("consistency_memory", {})
    # memory = ConsistencyMemory.from_dict(memory_data) if memory_data else ConsistencyMemory()
    # print(f"[Agent 3: Writer] 一致性记忆初始化，已有 {len(memory)} 条记录")
    
    # 4. 循环生成
    for chapter in plan:
        chap_id = chapter["id"]
        schema = get_schema(chap_id)
        if not schema.prompts: continue

        print(f"--> 生成章节: {chap_id}")
        
        # A. 上下文准备
        sliced_info = planner_tools.slice_key_info(full_info, chap_id)
        context = f"【基本信息】\n{json.dumps(sliced_info, ensure_ascii=False)}\n"
        
        # A.1 注入前序章节依赖数据
        if schema.dep_chapters:
            dep_msg = writer_tools.format_dependency_context(all_data, schema.dep_chapters)
            if not dep_msg and schema.dep_chapters:
                print(f"    [Warn] {chap_id} 缺少依赖数据，生成可能受影响")
            # print("==================依赖的前序章节数据")
            # print(dep_msg)
            context += dep_msg
        
        # A.2 注入一致性记忆上下文（确保结论一致性）
        # memory_context = memory.get_context()
        # if memory_context:
        #     print("==================一致性记忆上下文")
        #     print(memory_context[:200] + "..." if len(memory_context) > 200 else memory_context)
        #     context += f"\n{memory_context}\n"
            
        # B. 执行 LLM
        chap_result = {}
        for p_name in schema.prompts:
            prompt_tpl = getattr(prompt_lib, p_name, None)
            if not prompt_tpl: continue
            
            # 强制追加格式约束指令
            strict_instruction = prompt_tpl + "\n\n【重要指令】\n1. 请直接输出 JSON 字符串，不要包含任何 Markdown 标记（如 ```json）。\n2. 不要输出任何解释、分析或思考过程。\n3. 确保 JSON 格式合法。"
            
            try:
                res = llm.invoke([
                    SystemMessage(content=strict_instruction),
                    HumanMessage(content=context)
                ],
                config={"callbacks":[]}
                )
                print("==================生成的内容")
                print(res.content)

                data = writer_tools.parse_llm_json(res.content)
                if isinstance(data, dict) and data:
                    chap_result.update(data)
                else:
                    print(f"    [Error] {p_name} 解析结果为空")
            except Exception as e:
                print(f"    [Error] 生成异常 {p_name}: {e}")
        
        # C. 写入磁盘 & 更新记忆
        if chap_result:
            all_data[chap_id] = chap_result
            # 实时保存
            with open(data_path, 'w', encoding='utf-8') as f:
                json.dump(all_data, f, ensure_ascii=False, indent=2)
            
            # C.1 更新一致性记忆（LLM 提取核心结论）
            # memory.add(chap_id, chap_result)
            # print(f"    [Memory] 章节 {chap_id} 结论已记录到一致性记忆")
        else:
            print(f"    [Warn] 章节 {chap_id} 未生成有效数据")
        
    # 5. 返回结果（包含更新后的记忆）
    return {
        "generated_data_path": data_path
        # "consistency_memory": memory.to_dict()
    }

workflow = StateGraph(ReportState)
workflow.add_node("writing", node_write)
workflow.set_entry_point("writing")
workflow.add_edge("writing", END)
agent = workflow.compile()
