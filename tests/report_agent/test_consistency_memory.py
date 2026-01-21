import pytest
from typing import Dict, Any

# 导入被测模块
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from crypto_agent.agents.report_agent.memory import ConsistencyMemory


class TestConsistencyMemoryInit:
    """测试 ConsistencyMemory 初始化"""
    
    def test_empty_init(self):
        """空初始化"""
        memory = ConsistencyMemory()
        assert len(memory) == 0
        assert not memory
    
    def test_init_with_data(self):
        """带初始数据初始化"""
        data = {"4.1.1": "测评结论:符合"}
        memory = ConsistencyMemory(initial_data=data)
        assert len(memory) == 1


class TestConsistencyMemoryGetContext:
    """测试 get_context 方法"""
    
    def test_empty_memory_returns_empty_string(self):
        """空记忆应返回空字符串"""
        memory = ConsistencyMemory()
        assert memory.get_context() == ""
    
    def test_single_chapter_memory(self):
        """单章节记忆应正确格式化"""
        memory = ConsistencyMemory({"4.1.1": "测评结论:符合"})
        result = memory.get_context()
        
        assert "【前序章节已确定的结论】" in result
        assert "4.1.1: 测评结论:符合" in result
        assert "保持逻辑一致" in result
    
    def test_multiple_chapter_memory(self):
        """多章节记忆应正确格式化"""
        memory = ConsistencyMemory({
            "4.1.1": "测评结论:符合",
            "4.1.2": "测评结论:不符合; 问题:视频存储不足90天"
        })
        result = memory.get_context()
        
        assert "4.1.1" in result
        assert "4.1.2" in result


class TestConsistencyMemoryAdd:
    """测试 add 方法"""
    
    def test_add_empty_content(self):
        """添加空内容不应记录"""
        memory = ConsistencyMemory()
        memory.add("4.1.1", {})
        assert len(memory) == 0
    
    def test_add_parsing_error_content(self):
        """解析错误的内容不应记录"""
        memory = ConsistencyMemory()
        memory.add("4.1.1", {"parsing_error": True, "raw_text_fallback": "text"})
        assert len(memory) == 0
    
    def test_add_valid_content(self):
        """有效内容应正确提取并记录"""
        memory = ConsistencyMemory()
        memory.add("4.1.1", {"测评结论": "符合"})
        
        assert len(memory) == 1
        data = memory.to_dict()
        assert "4.1.1" in data
        assert "符合" in data["4.1.1"]
    
    def test_add_multiple_fields(self):
        """应正确提取多个字段"""
        memory = ConsistencyMemory()
        memory.add("4.1.1", {
            "结论": "部分符合",
            "问题": "视频存储不足"
        })
        
        data = memory.to_dict()
        assert "部分符合" in data["4.1.1"]


class TestConsistencyMemorySerialization:
    """测试序列化/反序列化"""
    
    def test_to_dict(self):
        """to_dict 应返回字典副本"""
        original = {"4.1.1": "测评结论:符合"}
        memory = ConsistencyMemory(original)
        
        result = memory.to_dict()
        assert result == original
        assert result is not original  # 应是副本
    
    def test_from_dict(self):
        """from_dict 应正确反序列化"""
        data = {"4.1.1": "测评结论:符合"}
        memory = ConsistencyMemory.from_dict(data)
        
        assert len(memory) == 1
        assert memory.to_dict() == data
    
    def test_from_dict_with_none(self):
        """from_dict 处理 None"""
        memory = ConsistencyMemory.from_dict(None)
        assert len(memory) == 0


class TestIntegration:
    """集成测试"""
    
    def test_memory_workflow(self):
        """测试完整工作流程"""
        memory = ConsistencyMemory()
        
        # 模拟第一章生成
        memory.add("4.1.1", {"测评结论": "符合"})
        
        # 获取上下文给第二章
        context = memory.get_context()
        assert "4.1.1" in context
        assert "符合" in context
        
        # 模拟第二章生成
        memory.add("4.1.2", {"测评结论": "不符合", "问题": "存储不足"})
        
        # 序列化后可以恢复
        data = memory.to_dict()
        restored = ConsistencyMemory.from_dict(data)
        assert len(restored) == 2
