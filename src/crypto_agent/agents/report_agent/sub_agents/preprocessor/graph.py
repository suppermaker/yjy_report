from typing import TypedDict, Annotated
import os,json,re,requests
import logging
from dotenv import load_dotenv
import os
from langgraph.constants import END
from langgraph.graph import StateGraph, add_messages
# from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langchain_core.runnables import RunnableConfig
from langchain_core.messages import SystemMessage,HumanMessage,AIMessage
from crypto_agent.agents.report_agent.state import ReportState
from crypto_agent.agents.report_agent.sub_agents.preprocessor.prompts import ask_prompt
from crypto_agent.agents.report_agent.sub_agents.preprocessor.RAG.embedding import embedding, query
from crypto_agent.agents.image_agent.nodes.vision_node import vision_node
from crypto_agent.agents.report_agent.sub_agents.preprocessor.info import info_json
load_dotenv()
# openwebui上下文注入的模式匹配
_OPENWEBUI_PATTERN = re.compile(
    r"<openwebui_files>\s*(.*?)\s*</openwebui_files>",
    re.DOTALL | re.IGNORECASE
)
model = ChatOpenAI(
        model="qwen-max",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        api_key="sk-a628de6cb26f4fc08f173b87702c9009",
        temperature=0,
        openai_api_key=None
    )
def static_get_files(message: SystemMessage) -> dict[str, any]:
    content = message.content
    if not isinstance(content, str) or not content:
        # raise ValueError("SystemMessage.content为空或不是字符串，无法解析openwebui_files。")
        return {}

    m = _OPENWEBUI_PATTERN.search(content)
    if not m:
        # raise ValueError("未找到<openwebui_files>...</openwebui_files> 块。")
        return {}
    json_text = m.group(1).strip()
    try:
        return json.loads(json_text)
    except json.JSONDecodeError as e:
        # raise ValueError(f"openwebui_files JSON解析失败: {e}") from e
        return {}

def get_files(state: ReportState):
    print("解析文档列表中...")
    print("debug: messages:", state.get("messages", []))
    files = state.get("file_list", [])
    current_files = []
    for message in state.get("messages", []):
        if isinstance(message, SystemMessage):
            data = static_get_files(message).get("files", [])
            for f in data:
                if f not in files:
                    files.append(f)
                    current_files.append(f)
            # print(data)
    print("file_list:", files)
    print("current_files: ", current_files)
    return {"file_list": files, "current_files": current_files}
    
def vector_files(state: ReportState):
    print("向量化文件中...")
    # 通过代理获取用户解析后的文档内容
    FILE_API = "http://172.18.12.6:8106/get_file_info"
    file_content = state.get("file_content", [])
    uris = state.get("file_vector_uri", [])
    if state.get("current_files", []) != []:
        file_api_result = requests.get(FILE_API, params = {"ids": [k.get("id") for k in state["current_files"]]})
        for k in file_api_result.json():
            file_content.append(k)
        # print(file_api_result.json())
        # 将正文内容进行向量化存储
        for f in file_api_result.json():
            uri = f.get("id")[:12]
            if(uri not in uris):
                uris.append(embedding(uri, f.get("data").get("content")))
    print("向量化结束...") 
    return {"file_content": file_content, "file_vector_uri": uris}
def extract_text_from_content(content):
    # content 可能是 str 或 list(多模态parts) 或其他
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        texts = []
        for part in content:
            if isinstance(part, dict):
                # OpenAI / OpenWebUI 常见格式：{"type":"text","text":"..."}
                if part.get("type") == "text" and part.get("text"):
                    texts.append(str(part["text"]))
                # 有些实现可能是 {"text":"..."} 或 {"content":"..."}
                elif part.get("text"):
                    texts.append(str(part["text"]))
                elif part.get("content"):
                    texts.append(str(part["content"]))
            elif isinstance(part, str):
                texts.append(part)
        return "\n".join(t for t in texts if t)
    return str(content)
def parse_user_info(state: ReportState):
    # 获取用户文档全文string
    text_message = extract_text_from_content(state["messages"][-1].content)
    file_message = state.get("file_content", [])
    allowed_ids = {f.get("id") for f in (state.get("current_files") or []) if isinstance(f, dict) and f.get("id")}
    file_text = "\n\n".join((item.get("data") or {}).get("content", "") for item in file_message  if isinstance(item, dict) and (item.get("data") or {}).get("content") and item.get("id") in allowed_ids)
    ## 根据key去检索向量化后的用户文档
    # file_text = ""
    # for uid in state.get("file_vector_uri", []):
    #     for key, value in state.get("key_info", []).items():
    #         res = query(uid, key, 1)
    #         content = res[0][0].page_content if res else ""
    #         file_text += f"{key}: "
    #         file_text += content + "\n\n"
    
    print("检索完毕：", file_text)
    # file_text = str(query("系统名称"))
    user_message = file_text + "\n" + text_message
    ret = model.invoke(
        [
            SystemMessage(
                content=f"""
*你是密码测评信息抽取专家，作为商用密码应用安全性评估工作的前置处理，用户将提供给你被测系统的相关信息，你负责从用户提供的信息中提取是否存在规定的信息：{state["key_info"].keys()}，
*你需要尽可能提取详细信息，与规定信息字段有关的全部内容都应被提取完整；
*如果用户提供的信息中存在对应字段的值，则输出存在的字段的{{key, value}}的JSON(直接输出花括号，不要以Markdown格式的JSON输出)；
*如果一条都不存在，则严格固定输出{{}}；
*如果部分匹配，则只输出匹配到的key和value，形成json集合，没有匹配到value的key不输出到集合中；
**注意：只有用户提供的信息确为key对应的value才可以匹配，不允许将key匹配不符合key对应value的值。
**强制要求：严格输出JSON格式，以'{{'开头，以'}}'结尾，不许输出任何额外不符合JSON格式的字符。
                """),
            HumanMessage(content=user_message)
        ],
        config={"callbacks": []},
    )
    print("信息抽取结果：", ret.content)
    cleaned_content = ret.content.replace("```json", "").replace("```", "").strip()
    try:
        ret_message = json.loads(cleaned_content)
    except:
        # print("json解析出错，使用默认值")
        # 解析出错，调用大模型对错误格式进行处理
        ret = model.invoke(
        [
            SystemMessage(
                content=f"""
*你是信息格式化处理专家，负责将用户提供的信息格式化为标准的JSON格式。现用户提供的信息为非规范的JSON格式，请你将其修改为正确的规范的JSON格式。
*不要修改用户的JSON内部的内容，你只被允许做格式规范化，将JSON外部的无关内容删除
**强制要求：严格输出JSON格式，以'{{'开头，以'}}'结尾，不许输出任何额外不符合JSON格式的字符。
                """),
            HumanMessage(content=cleaned_content)
        ],
        config={"callbacks": []},
    )
        cleaned_content = ret.content.replace("```json", "").replace("```", "").strip()
        try:
            ret_message = json.loads(cleaned_content)
        except:
            ret_message = {}
    for key, val in ret_message.items():
        # if key in state["key_info"] and state["key_info"][key] is None:
        if key in state["key_info"]: # 允许用户更新之前的系统信息
            state["key_info"][key] = val
    return {"key_info": state["key_info"]}

def update_state(state: ReportState, config: RunnableConfig):
    # 检查修正数据，避免下次路由错误
    key_info = state.get("key_info")
    for k in key_info:
        if key_info.get(k) == None:
            key_info[k] = ""
    thread_id = config.get("configurable", {}).get("thread_id")
    user_id = config.get("configurable", {}).get("user_id")
    API_URL = "http://10.17.1.188:8081"
    # 查询当前对话是否存在在线维护记录
    res = requests.get(f"{API_URL}/reportContent/getReportContent?chatId={thread_id}&userId={user_id}")
    res = res.json()
    have_data = False
    for section, data_json in res.get("data", None).items():
        for key, v in data_json.items():
            if v :
                have_data = True

    # 无记录 -> 发送初始化数据，获取返回值，引导用户在线维护，不更新info_end
    if not have_data:
        # 发送
        key_info = state.get("key_info", {})
        key_info_chapter = {}
        for section, fields in info_json.items():
            # section 对应的 dict
            section_dict: Dict[str, Any] = {}
            for field in fields:
                section_dict[field] = key_info.get(field, None)
            key_info_chapter[section] = section_dict
        j ={ 
            "projectId": "3", 
            "fileId": "1", 
            "versionId": "1",
            "chatId" : thread_id, 
            "createBy": user_id, 
            "mapData": key_info_chapter
        }
        create_web = requests.post(f"{API_URL}/file/saveReport", json = j)
        print("创建接口发送消息：", j)
        print("创建接口返回结果：", create_web.json())
        url = f"{API_URL}/reportContent/getReportContent?chatId={thread_id}&userId={user_id}"
        return {"messages": [AIMessage(content = f"🔗 请[点击此处]({url})查看您的系统信息\n✅ 您可以在线检查并进行更新，如您无需修改，将立即为您生成报告。")], "key_info": key_info}
    # 有记录 -> 获取接口数据，组装数据，info_end更新为true
    else:
        print("key_info_chapter is :", res.get("data"))
        return {"info_end": True, "key_info_chapter": res.get("data"), "key_info": key_info}
def ask_user(state: ReportState):
    print("询问用户")
    need_ask = []
    for key, val in state["key_info"].items():
        if val is None:
            need_ask.append(key)
    print("need_ask", need_ask)
    ret_ask = model.invoke(
        [
            SystemMessage(content=ask_prompt),
            HumanMessage(content=f"""[need_ask]:{need_ask}""")
        ]
    )
    return {"messages": [ret_ask] }
def check_key_info(state: ReportState):
    user_message = state["messages"]
    for key,val in state["key_info"].items():
        if val is None:
            # 分析用户语义
            flag =  model.invoke(
                [
                    SystemMessage(
                        content=f"""
*你是一个路由节点，用于收集信息后的节点选择，系统首先收集用户必要信息，但是用户可以选择不再提供直接生成。
*下面提供给你一段用户的消息，如果用户明确希望不继续提供额外信息，而是根据现有信息立即生成报告，请你输出“continue”；否则输出“stop”。 
*如果用户只说明希望生成报告，你应当判定为“stop”，只有用户明确不再提供额外信息或者明确要求基于现有信息直接生成才为“continue”。
*注意，你只能输出“continue”或者“stop”，不要输出除此之外的任何额外字符和内容。 
                        """),
                    HumanMessage(content=next((m.content for m in reversed(state.get("messages") or []) if isinstance(m, HumanMessage)), None))
                ],
                config={"callbacks": []},
            )
            if flag.content == "continue":
                return "update_state"
            return "ask_user"
    return "update_state"
def init_node(state: ReportState):
    default_key_info = {
        "系统名称": None,
        "部署环境": None,
        "主要功能": None,
        "网络结构": None,
        "服务器部署": None,
        "安全区域": None,
        "是否有物理环境、外部接入、数据存储": None,
		"是否有密码技术进行物理访问身份鉴别": None,
		"是否有电子门禁，电子门禁的类型和关键技术":None,
		"是否有视频监控记录，视频记录完整性": None,
		"电子门禁和视频监控系统的后台存储日志，是否通过密码技术（如摘要、签名）防止被篡改": None,
		"网络拓扑图中，哪些边界部署了VPN或加密网关": None,
		"对外部设备接入内部网络，是否有证书认证或其他密码身份鉴别手段": None,
		"防火墙或网关的访问控制策略列表是否做了完整性保护": None,
		"服务器、数据库、网络设备登录时，是否采用了双因子认证": None,
		"设备远程管理（SSH、HTTPS等）使用的协议版本及加密算法": None,
		"系统日志、安全标记、重要可执行程序（如内核文件、关键服务）是否定期生成哈希值或签名以检测完整性": None,
		"业务系统登录页面的身份鉴别机制（是否使用UKey、数字证书、国密SSL协议等）": None,
		"应用层权限表（ACL）和安全标记是否进行了防篡改保护": None,
		"数据在互联网或内网传输时，采用何种加密协议": None,
		"数据库中敏感字段（或文件系统）是否加密，存储在什么介质上": None,
		"重要数据存储和传输时，是否附带了MAC（消息鉴别码）或电子签名": None,
		"业务流程中是否涉及电子签名、电子印章或时间戳": None,
		"系统使用了哪些密码产品，是否具备《商用密码产品认证证书》": None,
		"密钥管理制度": None,
		"是否有专门的密钥管理规程文档": None,
		"全套密码安全管理制度": None,
    }
    if "key_info" not in state or not isinstance(state["key_info"], dict):
        state["key_info"] = {}
    for k, v in default_key_info.items():
        state["key_info"].setdefault(k, v)
    # state["info_end"] = False
    # print("state[key_info]--------------", state["key_info"])
    return {"key_info": state["key_info"], "info_end": False}


async def image_process_adapter(state: ReportState, config: RunnableConfig):
    """
    调用 vision_node 来处理消息中的图片。
    它会把图片分类并存入 sessions_data/{thread_id}.json，
    并返回处理结果的消息（例如：'已归档 3 张图片...'）。
    """
    print("📸 [Image Adapter] 检查并处理图片...")

    # 调用原始的 vision_node
    # 注意：vision_node 是 async 的，需要 await
    result = await vision_node(state, config)

    # vision_node 返回的是 {'messages': [...], 'report_images': {...}}
    # 我们只需要将新生成的 AIMessage (告诉用户图片处理结果) 合并回主对话流
    # 我们忽略 'report_images' 键，因为 ReportState 可能没有定义这个字段，
    # 但图片数据已经被 vision_node 的副作用保存到本地 JSON 文件中了。

    new_messages = result.get("messages", [])

    # 如果 vision_node 返回了消息（比如“成功归档...”），我们把它返回给图以更新状态
    if new_messages:
        # 过滤掉“无新图片”这种干扰性消息，或者保留它取决于你的需求
        # 这里直接返回，让用户知道图片被处理了
        return {"messages": new_messages}

    return {}


builder = StateGraph(ReportState)
builder.add_node("init_node", init_node)
builder.add_node("get_files", get_files)
builder.add_node("parse_user_info", parse_user_info)
builder.add_node("ask_user", ask_user)
builder.add_node("update_state", update_state)
# --- 新增：注册图片处理节点 ---
builder.add_node("image_process_adapter", image_process_adapter)
builder.add_node("vector_files", vector_files)

builder.set_entry_point("init_node")


builder.add_edge("init_node", "get_files")
builder.add_edge("get_files", "vector_files")
builder.add_edge("vector_files", "image_process_adapter")
builder.add_edge("image_process_adapter", "parse_user_info")
builder.add_conditional_edges("parse_user_info", check_key_info)
builder.add_edge("update_state", END)

agent = builder.compile(name="文档处理智能体，用于解析文档；如果用户咨询密评信息是否完善或者提供密评信息进行密评任务，则必须路由到此")

capabilities = {"research"}
if __name__ == "__main__":
    # mess = input("输入内容：")
    # state = {
    #     "messages": [HumanMessage(content=mess)],
    #     # "key_info": key_info  # 初始时，所有字段为None
    # }
    # agent.invoke(state)
    # from IPython.display import Image, display
    # display(Image(agent.get_graph().draw_mermaid_png()))
    print(agent.get_graph().draw_mermaid())