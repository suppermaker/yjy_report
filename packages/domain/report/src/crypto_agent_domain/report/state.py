from typing import List, Dict, Any, TypedDict, Annotated
from langchain_core.messages import AnyMessage, AIMessage
from pydantic import BaseModel, Field
from langgraph.graph.message import add_messages


class SystemKeyInfo(BaseModel):
    """系统密测关键信息表"""
    system_name: str = Field(default="", description="被测系统名称")
    version: str = Field(default="", description="系统版本")
    deployment_mode: str = Field(default="", description="部署模式")
    crypto_protocols: List[str] = Field(default_factory=list, description="密码协议")
    is_complete: bool = Field(False, description="信息是否完整")
    missing_fields: List[str] = Field(default_factory=list, description="缺失字段")

class ReportState(TypedDict):
    """全局共享状态"""
    # 消息历史 
    messages: Annotated[List[AnyMessage], add_messages]
    
    # 原始输入
    user_input: str
    uploaded_files: List[str]
    template_file: str
    
    # --- 中间产物 ---
    key_info: Dict                  # 关键信息 (SystemKeyInfo dump)
    file_list: List                 # 用户上传文档{'files': [{'type': 'file', 'id': 'caef9c5d-c0af-4f2c-bda8-123f1c3b8df3', 'name': '被测系统情况.pdf'}, {'type': 'file', 'id': '85c809f0-d4c3-4c70-9d86-17171a369c39', 'name': '被测系统情况.docx'}], 'api': {'base_url': 'http://127.0.0.1:3081', 'get_file_meta': '/api/v1/files/{id}', 'get_file_raw_content': '/api/v1/files/{id}/content?attachment=true', 'get_file_extracted_text': '/api/v1/files/{id}/data/content'}}
    file_content: List              # 文档正文[{"file_name": "file_content"},...]
    file_vector_uri: List
    report_plan: List[Dict]         # 章节规划
    generated_content: Dict         # JSON内容 {section_id: text}
    generated_data_path:str
    report_draft_path: str          # 初稿路径
    current_files: List             #当前消息文件列表
    key_info_chapter: Dict
    core_info: Dict

    system_key_info_chapter2: Dict     # 被测系统核心信息（第二章）
    writer_chapter_index: int       # Writer 循环控制的索引，默认为 0
    writer_batch_index: int         # Writer 当前处理的批次索引
    writer_batches: List[List[str]] # Writer 按依赖预计算的批次计划
    
    # --- 最终产出 ---
    final_report_path: str          # 终稿路径
    download_ref: str               # 报告下载链接
    final_message: str              # 最终回复文本
    report_generated: bool          # 当前会话是否已经生成可编辑/可问答的报告

    info_end: bool
