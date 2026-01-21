from typing import List, Dict, Any, TypedDict, Annotated
from langchain_core.messages import AnyMessage, AIMessage
from pydantic import BaseModel, Field
import operator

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
    messages: Annotated[List[AnyMessage], operator.add]
    
    # 原始输入
    user_input: str
    uploaded_files: List[str]
    template_file: str
    
    # --- 中间产物 ---
    key_info: Dict                  # 关键信息 (SystemKeyInfo dump)
    report_plan: List[Dict]         # 章节规划
    generated_content: Dict         # JSON内容 {section_id: text}
    generated_data_path:str
    report_draft_path: str          # 初稿路径
    
    # --- 最终产出 ---
    final_report_path: str          # 终稿路径
    final_message: str              # 最终回复文本

    info_end: bool


