"""
一致性记忆模块

用于维护报告生成过程中的章节结论一致性，
确保后续章节与前序章节的结论逻辑保持一致。
"""

import logging
from typing import Dict, Any, Optional

logger = logging.getLogger(__name__)


class ConsistencyMemory:
    """
    一致性记忆类
    
    记录已生成章节的核心结论，并在撰写新章节时
    提供上下文约束，避免前后章节出现矛盾。
    
    使用示例:
        memory = ConsistencyMemory()
        
        # 生成章节后添加记忆
        memory.add("4.1.1", {"测评结论": "符合"})
        
        # 获取上下文用于下一章节
        context = memory.get_context()
        
        # 序列化/反序列化
        data = memory.to_dict()
        memory = ConsistencyMemory.from_dict(data)
    """
    
    # 结论类关键字
    CONCLUSION_KEYS = [
        "测评结论", "结论", "conclusion", "result", "评估结果",
        "符合性", "compliance", "判定结果", "assessment_result"
    ]
    
    # 发现类关键字
    FINDING_KEYS = [
        "关键发现", "问题", "findings", "issues", "风险点", "不符合项"
    ]
    
    # 长度限制配置
    FIELD_LIMIT = 100       # 单字段值限制
    LIST_ITEM_LIMIT = 50    # 列表项限制
    LIST_COUNT_LIMIT = 3    # 列表项数量限制
    TOTAL_LIMIT = 500       # 总摘要限制
    SEARCH_DEPTH = 2        # 嵌套搜索深度
    
    def __init__(self, initial_data: Optional[Dict[str, str]] = None):
        """
        初始化记忆
        
        Args:
            initial_data: 可选的初始记忆数据 {章节ID: 结论摘要}
        """
        self._memory: Dict[str, str] = dict(initial_data) if initial_data else {}
    
    def add(self, chapter_id: str, content: Dict[str, Any]) -> None:
        """
        从章节内容中提取结论并添加到记忆
        
        Args:
            chapter_id: 章节ID，如 "4.1.1"
            content: LLM 生成的章节内容字典
        """
        summary = self._extract_summary(content, chapter_id)
        if summary:
            self._memory[chapter_id] = summary
            logger.info(f"记录章节 {chapter_id} 结论: {summary[:50]}...")
    
    def get_context(self) -> str:
        """
        获取格式化的记忆上下文
        
        Returns:
            自然语言描述的记忆上下文，可直接注入 Prompt
            如果记忆为空则返回空字符串
        """
        if not self._memory:
            return ""
        
        context_parts = ["【前序章节已确定的结论】"]
        for chapter_id, summary in self._memory.items():
            context_parts.append(f"- {chapter_id}: {summary}")
        
        context_parts.append("\n请在生成本章节内容时，确保与上述已确定结论保持逻辑一致，避免矛盾。")
        
        return "\n".join(context_parts)
    
    def to_dict(self) -> Dict[str, str]:
        """
        序列化为字典（用于状态持久化）
        
        Returns:
            记忆数据的字典副本
        """
        return dict(self._memory)
    
    @classmethod
    def from_dict(cls, data: Optional[Dict[str, str]]) -> "ConsistencyMemory":
        """
        从字典反序列化
        
        Args:
            data: 记忆数据字典
            
        Returns:
            ConsistencyMemory 实例
        """
        return cls(initial_data=data)
    
    def __len__(self) -> int:
        """返回记忆的章节数"""
        return len(self._memory)
    
    def __bool__(self) -> bool:
        """记忆是否非空"""
        return bool(self._memory)
    
    def _extract_summary(self, content: Dict[str, Any], chapter_id: str) -> str:
        """
        从内容中提取核心结论摘要
        
        Args:
            content: 章节内容字典
            chapter_id: 章节ID（用于日志）
            
        Returns:
            精炼的结论摘要字符串
        """
        if not content or not isinstance(content, dict):
            return ""
        
        # 跳过解析失败的内容
        if content.get("parsing_error"):
            return ""
        
        summary_parts = []
        
        # 提取结论类字段
        for key in self.CONCLUSION_KEYS:
            if key in content:
                value = content[key]
                if isinstance(value, str) and value.strip():
                    summary_parts.append(f"{key}:{value[:self.FIELD_LIMIT]}")
        
        # 提取发现类字段
        for key in self.FINDING_KEYS:
            if key in content:
                value = content[key]
                if isinstance(value, str) and value.strip():
                    summary_parts.append(f"{key}:{value[:self.FIELD_LIMIT]}")
                elif isinstance(value, list) and value:
                    items = [str(v)[:self.LIST_ITEM_LIMIT] for v in value[:self.LIST_COUNT_LIMIT]]
                    summary_parts.append(f"{key}:{';'.join(items)}")
        
        # 递归搜索嵌套结构
        if not summary_parts:
            self._search_nested(content, summary_parts)
        
        if not summary_parts:
            logger.debug(f"章节 {chapter_id} 未提取到核心结论")
            return ""
        
        # 限制总长度
        result = "; ".join(summary_parts)
        if len(result) > self.TOTAL_LIMIT:
            result = result[:self.TOTAL_LIMIT] + "..."
        
        return result
    
    def _search_nested(self, obj: Any, summary_parts: list, depth: int = 0) -> None:
        """
        递归搜索嵌套字典中的结论
        
        Args:
            obj: 要搜索的对象
            summary_parts: 结果收集列表
            depth: 当前递归深度
        """
        if depth > self.SEARCH_DEPTH:
            return
        
        if isinstance(obj, dict):
            for k, v in obj.items():
                if any(ck in str(k).lower() for ck in ["结论", "conclusion", "result"]):
                    if isinstance(v, str) and v.strip():
                        summary_parts.append(f"{k}:{v[:self.FIELD_LIMIT]}")
                elif isinstance(v, (dict, list)):
                    self._search_nested(v, summary_parts, depth + 1)
        elif isinstance(obj, list):
            for item in obj[:3]:
                self._search_nested(item, summary_parts, depth + 1)
