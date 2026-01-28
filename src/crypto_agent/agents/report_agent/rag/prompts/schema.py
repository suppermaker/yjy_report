from typing import List, Optional, Dict
from pydantic import BaseModel

class ChapterSchema(BaseModel):
    prompts: List[str]            # 对应的 Prompt 变量名 (支持多个)
    # key_info_filter: List[str]    # 从全局 key_info 提取的字段 (None=全部, []=不取)
    key_info_filter: Optional[List[str]] = None
    dep_chapters: List[str]       # 依赖的前序章节ID

CHAPTER_SCHEMAS: Dict[str, ChapterSchema] = {
    # === A.1 物理和环境安全 ===
    "appendix_a_1": ChapterSchema(
        prompts=["prompt_A_1_table1"],
        key_info_filter=[
            "系统名称",
            "部署环境",
            "是否有物理环境、外部接入、数据存储",
            "是否有密码技术进行物理访问身份鉴别",
            "是否有电子门禁，电子门禁的类型和关键技术",
            "是否有视频监控记录，视频记录完整性",
            "电子门禁和视频监控系统的后台存储日志，是否通过密码技术（如摘要、签名）防止被篡改"
        ],
        dep_chapters=[]
    ),
    # === A.2 网络和通信安全 ===
    "appendix_a_2": ChapterSchema(
        prompts=["prompt_A_2_table1"],
        key_info_filter=[
            "系统名称",
            "网络结构",
            "安全区域",
            "网络拓扑图中，哪些边界部署了VPN或加密网关",
            "数据在互联网或内网传输时，采用何种加密协议",
            "对外部设备接入内部网络，是否有证书认证或其他密码身份鉴别手段", 
            "防火墙或网关的访问控制策略列表是否做了完整性保护"  
        ],
        dep_chapters=[]
    ),

    # === A.3 设备和计算安全 ===
    "appendix_a_3": ChapterSchema(
        prompts=["prompt_A_3_table1"],
        key_info_filter=[
            "系统名称",
            "服务器部署",
            "对外部设备接入内部网络，是否有证书认证或其他密码身份鉴别手段",
            "服务器、数据库、网络设备登录时，是否采用了双因子认证",
            "设备远程管理（SSH、HTTPS等）使用的协议版本及加密算法",
            "系统日志、安全标记、重要可执行程序（如内核文件、关键服务）是否定期生成哈希值或签名以检测完整性",
            "应用层权限表（ACL）和安全标记是否进行了防篡改保护"    
        ],
        dep_chapters=[]
    ),

    # === A.4 应用和数据安全 ===
    "appendix_a_4": ChapterSchema(
        prompts=["prompt_A_4_table1"],
        key_info_filter=[
            "系统名称",
            "主要功能",
            "业务系统登录页面的身份鉴别机制（是否使用UKey、数字证书、国密SSL协议等）",
            "应用层权限表（ACL）和安全标记是否进行了防篡改保护",
            "数据在互联网或内网传输时，采用何种加密协议",       
            "数据库中敏感字段（或文件系统）是否加密，存储在什么介质上",
            "重要数据存储和传输时，是否附带了MAC（消息鉴别码）或电子签名",
            "业务流程中是否涉及电子签名、电子印章或时间戳"
        ],
        dep_chapters=["appendix_a_2"]
    ),
    # === A.5 管理制度 ===
    "appendix_a_5": ChapterSchema(
        prompts=["prompt_A_5_table1"],
        key_info_filter=[
            "系统名称",
            "全套密码安全管理制度",
            "是否有专门的密钥管理规程文档",
            "密钥管理制度"
        ],
        dep_chapters=[]
    ),

    # === A.6 人员管理 ===
    "appendix_a_6": ChapterSchema(
        prompts=["prompt_A_6_table1"],
        key_info_filter=[
            "系统名称",
            "全套密码安全管理制度"
        ],
        dep_chapters=[]
    ),

    # === A.7 建设运行 ===
    "appendix_a_7": ChapterSchema(
        prompts=["prompt_A_7_table1"],
        key_info_filter=[
            "系统名称",
            "全套密码安全管理制度",
            "系统使用了哪些密码产品，是否具备《商用密码产品认证证书》"
        ],
        dep_chapters=[]
    ),

    # === A.8 应急处置 ===
    "appendix_a_8": ChapterSchema(
        prompts=["prompt_A_8_table1"],
        key_info_filter=[
            "系统名称",
            "全套密码安全管理制度"
        ],
        dep_chapters=[]
    ),
    # --- 第一章 ---
    "section_1_1": ChapterSchema(
        prompts=["prompt_1_1_context_1"], 
        key_info_filter=["系统名称"], 
        dep_chapters=[]
    ),
    "section_1_3_1": ChapterSchema(
        prompts=["prompt_1_3_1_table_1"], 
        key_info_filter=[], 
        dep_chapters=[]
    ),
    "section_1_3_2": ChapterSchema(
        prompts=["prompt_1_3_2_context_1"], 
        key_info_filter=[], 
        dep_chapters=[]
    ),
    "section_1_3_3": ChapterSchema(
        prompts=["prompt_1_3_3_context_1"], 
        key_info_filter=[], 
        dep_chapters=[]
    ),
    "section_1_3_4": ChapterSchema(
        prompts=["prompt_1_3_4_context_1"], 
        key_info_filter=[], 
        dep_chapters=[]
    ),
    "section_1_4": ChapterSchema(
        prompts=["prompt_1_4_context_1"], 
        key_info_filter=["系统名称"], 
        dep_chapters=[]
    ),
    # === 第二章 ===
    "section_2_1": ChapterSchema(
        prompts = ["prompt_2_1_content_1"],
        key_info_filter = [
            "系统名称",
            "主要功能",
            "部署环境",
        ],
        dep_chapters = []
    ),
    "section_2_2": ChapterSchema(
        prompts = ["prompt_2_2_content_1"],
        key_info_filter = [
            "网络结构",
            "安全区域",
            "服务器部署",
            "网络拓扑图中，哪些边界部署了VPN或加密网关",
            "是否有物理环境、外部接入、数据存储"
        ],
        dep_chapters = []
    ),
    "section_2_3_1": ChapterSchema(
        prompts = ["prompt_2_3_1_content_1"],
        key_info_filter = [
            "是否有物理环境、外部接入、数据存储",
            "是否有密码技术进行物理访问身份鉴别",
            "是否有电子门禁，电子门禁的类型和关键技术",
            "是否有视频监控记录，视频记录完整性",
            "电子门禁和视频监控系统的后台存储日志，是否通过密码技术（如摘要、签名）防止被篡改",
            "系统使用了哪些密码产品，是否具备《商用密码产品认证证书》"
        ],
        dep_chapters = []
    ),
    "section_2_3_2": ChapterSchema(
        prompts = ["prompt_2_3_2_content_1"],
        key_info_filter = [
            "网络拓扑图中，哪些边界部署了VPN或加密网关",
            "对外部设备接入内部网络，是否有证书认证或其他密码身份鉴别手段",
            "防火墙或网关的访问控制策略列表是否做了完整性保护",
            "数据在互联网或内网传输时，采用何种加密协议",
            "系统使用了哪些密码产品，是否具备《商用密码产品认证证书》"
        ],
        dep_chapters = []
    ),
    "section_2_3_3": ChapterSchema(
        prompts = ["prompt_2_3_3_content_1"],
        key_info_filter = [
            "服务器、数据库、网络设备登录时，是否采用了双因子认证",
            "设备远程管理（SSH、HTTPS等）使用的协议版本及加密算法",
            "系统日志、安全标记、重要可执行程序（如内核文件、关键服务）是否定期生成哈希值或签名以检测完整性",
            "系统使用了哪些密码产品，是否具备《商用密码产品认证证书》"
        ],
        dep_chapters = []
    ),
    "section_2_3_4": ChapterSchema(
        prompts = ["prompt_2_3_4_content_1"],
        key_info_filter = [
            "业务系统登录页面的身份鉴别机制（是否使用UKey、数字证书、国密SSL协议等）",
            "应用层权限表（ACL）和安全标记是否进行了防篡改保护",
            "数据库中敏感字段（或文件系统）是否加密，存储在什么介质上",
            "重要数据存储和传输时，是否附带了MAC（消息鉴别码）或电子签名",
            "业务流程中是否涉及电子签名、电子印章或时间戳",
            "密钥管理制度",
            "是否有专门的密钥管理规程文档",
            "全套密码安全管理制度"
        ],
        dep_chapters = []
    ),
    "section_2_4_1": ChapterSchema(
        prompts = ["prompt_2_4_1_table_1"],
        key_info_filter = [
            "是否有物理环境、外部接入、数据存储",
            "部署环境"
        ],
        dep_chapters = []
    ),
    "section_2_4_2": ChapterSchema(
        prompts = ["prompt_2_4_2_table_1"],
        key_info_filter = [
            "是否有电子门禁，电子门禁的类型和关键技术",
            "是否有视频监控记录，视频记录完整性",
            "是否有密码技术进行物理访问身份鉴别",
            "电子门禁和视频监控系统的后台存储日志，是否通过密码技术（如摘要、签名）防止被篡改"
        ],
        dep_chapters = ["section_2_4_1"]
    ),
    "section_2_4_3": ChapterSchema(
        prompts = ["prompt_2_4_3_table_1"],
        key_info_filter = [
		    "系统使用了哪些密码产品，是否具备《商用密码产品认证证书》",
            "部署环境",
            "网络拓扑图中,哪些边界部署了VPN或加密网关"
        ],
        dep_chapters = []
    ),
    "section_2_4_4": ChapterSchema(
        prompts = ["prompt_2_4_4_table_1"],
        key_info_filter = [
            "服务器部署",
            "部署环境",
            "系统名称"
        ],
        dep_chapters = []
    ),
    "section_2_4_5": ChapterSchema(
        prompts = ["prompt_2_4_5_table_1"],
        key_info_filter = [
            "网络拓扑图中，哪些边界部署了VPN或加密网关",
            "防火墙或网关的访问控制策略列表是否做了完整性保护",
            "对外部设备接入内部网络，是否有证书认证或其他密码身份鉴别手段",
            "设备远程管理（SSH、HTTPS等）使用的协议版本及加密算法",
            "部署环境",
            "网络结构"
        ],
        dep_chapters = []
    ),
    "section_2_4_6": ChapterSchema(
        prompts = ["prompt_2_4_6_table_1"],
        key_info_filter = [
            "服务器部署",
		    "主要功能",
            "数据库中敏感字段（或文件系统）是否加密，存储在什么介质上",
            "系统名称"
        ],
        dep_chapters = []
    ),
    "section_2_4_7": ChapterSchema(
        prompts = ["prompt_2_4_7_table_1"],
        key_info_filter = [
            "主要功能",
            "系统名称"
        ],
        dep_chapters = []
    ),
    "section_2_4_8": ChapterSchema(
        prompts = ["prompt_2_4_8_table_1"],
        key_info_filter = [
            "数据库中敏感字段（或文件系统）是否加密，存储在什么介质上",
            "重要数据存储和传输时，是否附带了MAC（消息鉴别码）或电子签名",
            "系统名称",
            "主要功能"
        ],
        dep_chapters = []
    ),
    "section_2_4_9": ChapterSchema(
        prompts = ["prompt_2_4_9_table_1"],
        key_info_filter = [
            "全套密码安全管理制度",
            "是否有专门的密钥管理规程文档",
            "密钥管理制度",
            "系统名称"
        ],
        dep_chapters = []
    ),
    "section_2_4_10": ChapterSchema(
        prompts = ["prompt_2_4_10_table_1"],
        key_info_filter = [],
        dep_chapters = []
    ),
    "section_2_5": ChapterSchema(
        prompts = ["prompt_2_5_table_1"],
        key_info_filter = [
		    "系统使用了哪些密码产品，是否具备《商用密码产品认证证书》"
        ],
        dep_chapters = []
    ),
    "section_2_7": ChapterSchema(
        prompts = ["prompt_2_7_content_1"],
        key_info_filter = [],
        dep_chapters = []
    ),

    # --- 第三章 ---
    "section_3_1_2": ChapterSchema(
        prompts=["prompt_3_1_2_context_1"], 
        key_info_filter=[], 
        dep_chapters=[]
    ),
    "section_3_1_3": ChapterSchema(
        prompts=["prompt_3_1_3_table_1"], 
        key_info_filter=[
            "部署环境",
            "是否有物理环境、外部接入、数据存储",
            "网络结构",
            "对外部设备接入内部网络，是否有证书认证或其他密码身份鉴别手段",
            "系统日志、安全标记、重要可执行程序（如内核文件、关键服务）是否定期生成哈希值或签名以检测完整性",
            "应用层权限表（ACL）和安全标记是否进行了防篡改保护",
            "业务流程中是否涉及电子签名、电子印章或时间戳"
        ], 
        dep_chapters=[]
    ),
    "section_3_2_2": ChapterSchema(
        prompts=["prompt_3_2_2_table_1"], 
        key_info_filter=[], 
        dep_chapters=[]
    ),
    "section_3_2_3": ChapterSchema(
        prompts=["prompt_3_2_3_content_1"], 
        key_info_filter=[
            "系统名称",
            "主要功能",
            "网络结构",
            "网络拓扑图中，哪些边界部署了VPN或加密网关",
            "设备远程管理（SSH、HTTPS等）使用的协议版本及加密算法",
            "业务系统登录页面的身份鉴别机制（是否使用UKey、数字证书、国密SSL协议等）",
            "部署环境"
        ], 
        dep_chapters=[]
    ),
    "section_3_3_2_1": ChapterSchema(
        prompts=[
            "prompt_3_3_2_1_table_1",
            "prompt_3_3_2_1_table_2",
            "prompt_3_3_2_1_table_3",
            "prompt_3_3_2_1_table_4"
        ], 
        key_info_filter=[
            "系统名称",
            "主要功能",
            "部署环境",
            "网络结构",
            "服务器部署",
            "网络拓扑图中，哪些边界部署了VPN或加密网关",
            "设备远程管理（SSH、HTTPS等）使用的协议版本及加密算法",
            "系统使用了哪些密码产品，是否具备《商用密码产品认证证书》",
            "数据库中敏感字段（或文件系统）是否加密，存储在什么介质上",
            "是否有物理环境、外部接入、数据存储"
        ], 
        dep_chapters=[]
    ),


    # === 4.1.1.1 物理汇总 ===
    "section_4_1_1_1": ChapterSchema(
        prompts=["prompt_4_1_1_1_table1"],
        # 只需要知道系统名和是否有物理环境即可，具体得分依赖 appendix_a_1
        key_info_filter=[
            "系统名称", 
            "是否有物理环境、外部接入、数据存储"
        ],
        dep_chapters=["appendix_a_1"]
    ),
    # === 4.1.1.2 汇总分析 ===
    "section_4_1_1_2": ChapterSchema(
        prompts=["prompt_4_1_1_2_content1"],
        key_info_filter=[
            "系统名称",
            "部署环境",
            "是否有物理环境、外部接入、数据存储",
            "是否有密码技术进行物理访问身份鉴别",
            "是否有电子门禁，电子门禁的类型和关键技术",
            "是否有视频监控记录，视频记录完整性",
            "电子门禁和视频监控系统的后台存储日志，是否通过密码技术（如摘要、签名）防止被篡改"
            ],
        dep_chapters=["section_4_1_1_1"]
    ),
    # === 4.1.2.1 网络汇总 ===
    "section_4_1_2_1": ChapterSchema(
        prompts=["prompt_4_1_2_1_table1"],
        # 只需要知道系统名和是否有物理环境即可，具体得分依赖 appendix_a_2
        key_info_filter=[
            "系统名称", 
            "网络结构"
        ],
        dep_chapters=["appendix_a_2"]
    ),
    "section_4_1_2_2": ChapterSchema(
        prompts=["prompt_4_1_2_2_content1"],
        key_info_filter=[
            "系统名称",
            "网络结构",
            "安全区域",
            "网络拓扑图中，哪些边界部署了VPN或加密网关",
            "数据在互联网或内网传输时，采用何种加密协议",
            "对外部设备接入内部网络，是否有证书认证或其他密码身份鉴别手段", 
            "防火墙或网关的访问控制策略列表是否做了完整性保护"  
            ],
        dep_chapters=["section_4_1_2_1"]
    ),


    # --- 4.1.3.1 设备安全汇总 ---
    "section_4_1_3_1": ChapterSchema(
        prompts=["prompt_4_1_3_1_table1"],
        key_info_filter=["系统名称", "服务器部署"],
        dep_chapters=["appendix_a_3"]
    ),
    "section_4_1_3_2": ChapterSchema(
        prompts=["prompt_4_1_3_2_content1"],
        key_info_filter=[
            "系统名称",
            "服务器部署",
            "对外部设备接入内部网络，是否有证书认证或其他密码身份鉴别手段",
            "服务器、数据库、网络设备登录时，是否采用了双因子认证",
            "设备远程管理（SSH、HTTPS等）使用的协议版本及加密算法",
            "系统日志、安全标记、重要可执行程序（如内核文件、关键服务）是否定期生成哈希值或签名以检测完整性",
            "应用层权限表（ACL）和安全标记是否进行了防篡改保护"
            ],
        dep_chapters=["section_4_1_3_1"]
    ),


    # --- 4.1.4.1 应用安全汇总 (涉及4个表/Prompts) ---
    "section_4_1_4_1": ChapterSchema(
        prompts=[
            "prompt_4_1_4_1_table1",
            "prompt_4_1_4_1_table2",
            "prompt_4_1_4_1_table3",
            "prompt_4_1_4_1_table4"
        ],
        key_info_filter=["系统名称", "主要功能"],
        dep_chapters=["appendix_a_4"]
    ),
    "section_4_1_4_2": ChapterSchema(
        prompts=["prompt_4_1_4_2_content1"],
        key_info_filter=[
            "系统名称",
            "主要功能",
            "业务系统登录页面的身份鉴别机制（是否使用UKey、数字证书、国密SSL协议等）",
            "应用层权限表（ACL）和安全标记是否进行了防篡改保护",
            "数据在互联网或内网传输时，采用何种加密协议",       
            "数据库中敏感字段（或文件系统）是否加密，存储在什么介质上",
            "重要数据存储和传输时，是否附带了MAC（消息鉴别码）或电子签名",
            "业务流程中是否涉及电子签名、电子印章或时间戳"
            ],
        dep_chapters=["section_4_1_4_1"]
    ),


    # --- 4.2.x.1 管理类汇总 ---
    "section_4_2_1_1": ChapterSchema( # 管理制度
        prompts=["prompt_4_2_1_1_table1"],
        key_info_filter=["系统名称"],
        dep_chapters=["appendix_a_5"]
    ),
    "section_4_2_1_2": ChapterSchema(
        prompts=["prompt_4_2_1_2_content1"], 
        key_info_filter=[
            "系统名称",
            "全套密码安全管理制度",
            "是否有专门的密钥管理规程文档",
            "密钥管理制度"
            ], 
        dep_chapters=["section_4_2_1_1"]
    ),

    "section_4_2_2_1": ChapterSchema( # 人员管理
        prompts=["prompt_4_2_2_1_table1"],
        key_info_filter=["系统名称"],
        dep_chapters=["appendix_a_6"]
    ),
    "section_4_2_2_2": ChapterSchema(
        prompts=["prompt_4_2_2_2_content1"], 
        key_info_filter=[
            "系统名称",
            "全套密码安全管理制度"
            ], 
        dep_chapters=["section_4_2_2_1"]
    ),
    "section_4_2_3_1": ChapterSchema( # 建设运行
        prompts=["prompt_4_2_3_1_table1"],
        key_info_filter=["系统名称"],
        dep_chapters=["appendix_a_7"]
    ),
    "section_4_2_3_2": ChapterSchema(
        prompts=["prompt_4_2_3_2_content1"], 
        key_info_filter=[
            "系统名称",
            "全套密码安全管理制度",
            "系统使用了哪些密码产品，是否具备《商用密码产品认证证书》"
            ], 
        dep_chapters=["section_4_2_3_1"]
    ),
    "section_4_2_4_1": ChapterSchema( # 应急处置
        prompts=["prompt_4_2_4_1_table1"],
        key_info_filter=["系统名称"],
        dep_chapters=["appendix_a_8"]
    ),
    "section_4_2_4_2": ChapterSchema(
        prompts=["prompt_4_2_4_2_content1"], 
        key_info_filter=[
            "系统名称",
            "全套密码安全管理制度"
            ], 
        dep_chapters=["section_4_2_4_1"]
    ),
    # --- 第五、六、七章 ---
    "section_5_1": ChapterSchema(
        prompts=["prompt_5_1_table1"], 
        key_info_filter=[], 
        dep_chapters=["appendix_a_4"]
    ),
    "section_5_2": ChapterSchema(
        prompts=["prompt_5_2_table1"], 
        key_info_filter=[], 
        dep_chapters=["appendix_a_1","appendix_a_2","appendix_a_3","appendix_a_4","appendix_a_5","appendix_a_6","appendix_a_7","appendix_a_8"]
    ),
    "section_6": ChapterSchema(
        prompts=["prompt_6"], 
        key_info_filter=[], 
        dep_chapters=["appendix_a_1","appendix_a_2","appendix_a_3","appendix_a_4","appendix_a_5","appendix_a_6","appendix_a_7","appendix_a_8",
                      "section_4_1_1_1","section_4_1_2_1","section_4_1_3_1","section_4_1_4_1","section_4_2_1_1","section_4_2_2_1","section_4_2_3_1","section_4_2_4_1"]
    ),
    "section_7": ChapterSchema(
        prompts=["prompt_7_content1"], 
        key_info_filter=["系统名称"], 
        dep_chapters=["section_5_2","section_6"]
    ),

    # --- 前置摘要 ---
    "front_statement": ChapterSchema(
        prompts=["prompt_0_content1"], 
        key_info_filter=["系统名称"], 
        dep_chapters=[]
    ),
    
    "front_conclusion": ChapterSchema(
        prompts=["prompt_0_table2"], 
        key_info_filter=[
            "系统名称",
            "部署环境",
            "主要功能",
            "网络结构",
            "服务器部署",
            "安全区域"
        ], 
        dep_chapters=["section_5_2","section_6","section_7"]
    ),
    "front_overall_3_1": ChapterSchema(
        prompts=["prompt_0_content3_1"],
        key_info_filter=[], 
        dep_chapters=["section_5_2","section_6"]
    ),
    "front_overall_3_2": ChapterSchema(
        prompts=["prompt_0_content3_2"], 
        key_info_filter=[], 
        dep_chapters=["section_4_1_1_1","section_4_1_1_2"]
    ),
    "front_overall_3_3": ChapterSchema(
        prompts=["prompt_0_content3_3"], 
        key_info_filter=[], 
        dep_chapters=["section_4_1_2_1","section_4_1_2_2"]
    ),
    "front_overall_3_4": ChapterSchema(
        prompts=["prompt_0_content3_4"], 
        key_info_filter=[], 
        dep_chapters=["section_4_1_3_1","section_4_1_3_2"]
    ),
    "front_overall_3_5": ChapterSchema(
        prompts=["prompt_0_content3_5"], 
        key_info_filter=[], 
        dep_chapters=["section_4_1_4_1","section_4_1_4_2"]
    ),
    "front_overall_3_6": ChapterSchema(
        prompts=["prompt_0_content3_6"], 
        key_info_filter=[], 
        dep_chapters=["section_4_2_1_1","section_4_2_1_2"]
    ),
    "front_overall_3_7": ChapterSchema(
        prompts=["prompt_0_content3_7"], 
        key_info_filter=[], 
        dep_chapters=["section_4_2_2_1","section_4_2_2_2"]
    ),
    "front_overall_3_8": ChapterSchema(
        prompts=["prompt_0_content3_8"], 
        key_info_filter=[], 
        dep_chapters=["section_4_2_3_1","section_4_2_3_2"]
    ),
    "front_overall_3_9": ChapterSchema(
        prompts=["prompt_0_content3_9"], 
        key_info_filter=[], 
        dep_chapters=["section_4_2_4_1","section_4_2_4_2"]
    ),
    "front_overall_3_10": ChapterSchema(
        prompts=["prompt_0_content3_10"], 
        key_info_filter=["系统名称"], 
        dep_chapters=["section_7"]
    ),
    "front_suggestions_4_1": ChapterSchema(
        prompts=["prompt_0_content4_1"], 
        key_info_filter=[], 
        dep_chapters=["section_6"]
    ),
    "front_suggestions_4_2": ChapterSchema(
        prompts=["prompt_0_content4_2"], 
        key_info_filter=[], 
        dep_chapters=["section_6"]
    ),
    "front_suggestions_4_3": ChapterSchema(
        prompts=["prompt_0_content4_3"], 
        key_info_filter=[], 
        dep_chapters=["section_6"]
    ),
    "front_suggestions_4_4": ChapterSchema(
        prompts=["prompt_0_content4_4"], 
        key_info_filter=[], 
        dep_chapters=["section_6"]
    ),
    "front_suggestions_4_5": ChapterSchema(
        prompts=["prompt_0_content4_5"], 
        key_info_filter=[], 
        dep_chapters=["section_6"]
    ),
    "front_suggestions_4_6": ChapterSchema(
        prompts=["prompt_0_content4_6"], 
        key_info_filter=[], 
        dep_chapters=["section_6"]
    ),
    "front_suggestions_4_7": ChapterSchema(
        prompts=["prompt_0_content4_7"], 
        key_info_filter=[], 
        dep_chapters=["section_6"]
    ),
    "front_suggestions_4_8": ChapterSchema(
        prompts=["prompt_0_content4_8"], 
        key_info_filter=[], 
        dep_chapters=["section_6"]
    )



    

}

# 默认空 Schema 用于容错
# DEFAULT_SCHEMA = ChapterSchema(prompts=[], key_info_filter=None, dep_chapters=[], semantics_ref=None)

def get_schema(chapter_id: str) -> ChapterSchema:
    return CHAPTER_SCHEMAS.get(chapter_id, CHAPTER_SCHEMAS)