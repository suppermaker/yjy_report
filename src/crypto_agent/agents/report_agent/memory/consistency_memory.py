"""
一致性记忆模块

用于维护报告生成过程中的章节结论一致性，
确保后续章节与前序章节的结论逻辑保持一致。

使用 LLM (qwen3-max) 智能提取章节核心结论。
"""

import os
import json
import logging
from typing import Dict, Any, Optional

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage

logger = logging.getLogger(__name__)


# 结论提取 Prompt
EXTRACT_CONCLUSION_PROMPT = """请从以下章节内容中提取核心结论和关键发现。

## 章节ID
{chapter_id}

## 章节内容
```json
{content}
```

## 提取要求
1. 提取测评结论（符合/部分符合/不符合/不适用）
2. 提取主要问题或发现（如有）
3. 提取关键数值或评分（如 total_v1, score 等）

## 输出格式
请直接输出简洁的摘要，格式如下（不超过200字）：
结论:xxx; 问题:xxx（如无问题则省略）

示例输出：
结论:部分符合; 物理安全total_v1=不符合,v2=符合; 问题:视频监控未采用密码技术
"""


class ConsistencyMemory:
    """
    一致性记忆类
    
    记录已生成章节的核心结论，并在撰写新章节时
    提供上下文约束，避免前后章节出现矛盾。
    
    使用 LLM 智能提取结论，而非关键字匹配。
    
    使用示例:
        memory = ConsistencyMemory()
        
        # 生成章节后添加记忆（异步调用 LLM）
        memory.add("4.1.1", {"测评结论": "符合"})
        
        # 获取上下文用于下一章节
        context = memory.get_context()
        
        # 序列化/反序列化
        data = memory.to_dict()
        memory = ConsistencyMemory.from_dict(data)
    """
    
    # 摘要长度限制
    SUMMARY_LIMIT = 300
    
    def __init__(self, initial_data: Optional[Dict[str, str]] = None):
        """
        初始化记忆
        
        Args:
            initial_data: 可选的初始记忆数据 {章节ID: 结论摘要}
        """
        self._memory: Dict[str, str] = dict(initial_data) if initial_data else {}
        self._llm = self._init_llm()
    
    def _init_llm(self) -> ChatOpenAI:
        """初始化 LLM 客户端"""
        return ChatOpenAI(
            model="qwen3-max",
            temperature=0.1,
            api_key=os.getenv("QWEN_API_KEY"),
            base_url=os.getenv("QWEN_BASE_URL")
        )
    
    def add(self, chapter_id: str, content: Dict[str, Any]) -> None:
        """
        从章节内容中提取结论并添加到记忆
        
        Args:
            chapter_id: 章节ID，如 "4.1.1" 或 "section_4_1_1_1"
            content: LLM 生成的章节内容字典
        """
        if not content or not isinstance(content, dict):
            logger.warning(f"章节 {chapter_id} 内容为空或格式错误")
            return
        
        summary = self._extract_summary_llm(content, chapter_id)
        if summary:
            self._memory[chapter_id] = summary
            logger.info(f"[ConsistencyMemory] 记录章节 {chapter_id} 结论: {summary[:80]}...")
        else:
            logger.warning(f"[ConsistencyMemory] 章节 {chapter_id} 未能提取到结论")
    
    def _extract_summary_llm(self, content: Dict[str, Any], chapter_id: str) -> str:
        """
        使用 LLM 提取结论摘要
        
        Args:
            content: 章节内容字典
            chapter_id: 章节ID
            
        Returns:
            精炼的结论摘要字符串
        """
        try:
            # 构造 prompt
            content_str = json.dumps(content, ensure_ascii=False, indent=2)
            # 限制内容长度避免 token 过多
            if len(content_str) > 4000:
                content_str = content_str[:4000] + "\n...(内容已截断)"
            
            prompt = EXTRACT_CONCLUSION_PROMPT.format(
                chapter_id=chapter_id,
                content=content_str
            )
            
            # 调用 LLM
            response = self._llm.invoke(
                [HumanMessage(content=prompt)],
                config={"callbacks": []}
            )
            
            summary = response.content.strip()
            
            # 限制长度
            if len(summary) > self.SUMMARY_LIMIT:
                summary = summary[:self.SUMMARY_LIMIT] + "..."
            
            return summary
            
        except Exception as e:
            logger.error(f"[ConsistencyMemory] LLM 提取结论失败: {e}")
            return ""
    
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
    
    def clear(self) -> None:
        """清空记忆"""
        self._memory.clear()
        logger.info("[ConsistencyMemory] 记忆已清空")
