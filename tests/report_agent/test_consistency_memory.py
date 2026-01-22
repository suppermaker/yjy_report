import pytest
from typing import Dict, Any
from unittest.mock import Mock, patch

# 导入被测模块
import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..', 'src'))

from crypto_agent.agents.report_agent.memory import ConsistencyMemory


class TestConsistencyMemoryInit:
    """测试 ConsistencyMemory 初始化"""
    
    def test_empty_init(self):
        """空初始化"""
        with patch.object(ConsistencyMemory, '_init_llm', return_value=Mock()):
            memory = ConsistencyMemory()
            assert len(memory) == 0
            assert not memory
    
    def test_init_with_data(self):
        """带初始数据初始化"""
        with patch.object(ConsistencyMemory, '_init_llm', return_value=Mock()):
            data = {"4.1.1": "结论:符合"}
            memory = ConsistencyMemory(initial_data=data)
            assert len(memory) == 1


class TestConsistencyMemoryGetContext:
    """测试 get_context 方法"""
    
    def test_empty_memory_returns_empty_string(self):
        """空记忆应返回空字符串"""
        with patch.object(ConsistencyMemory, '_init_llm', return_value=Mock()):
            memory = ConsistencyMemory()
            assert memory.get_context() == ""
    
    def test_single_chapter_memory(self):
        """单章节记忆应正确格式化"""
        with patch.object(ConsistencyMemory, '_init_llm', return_value=Mock()):
            memory = ConsistencyMemory({"4.1.1": "结论:符合"})
            result = memory.get_context()
            
            assert "【前序章节已确定的结论】" in result
            assert "4.1.1: 结论:符合" in result
            assert "保持逻辑一致" in result
    
    def test_multiple_chapter_memory(self):
        """多章节记忆应正确格式化"""
        with patch.object(ConsistencyMemory, '_init_llm', return_value=Mock()):
            memory = ConsistencyMemory({
                "4.1.1": "结论:符合",
                "4.1.2": "结论:不符合; 问题:视频存储不足90天"
            })
            result = memory.get_context()
            
            assert "4.1.1" in result
            assert "4.1.2" in result


class TestConsistencyMemoryAdd:
    """测试 add 方法（需要 Mock LLM）"""
    
    def test_add_empty_content(self):
        """添加空内容不应记录"""
        with patch.object(ConsistencyMemory, '_init_llm', return_value=Mock()):
            memory = ConsistencyMemory()
            memory.add("4.1.1", {})
            assert len(memory) == 0
    
    def test_add_valid_content_with_mock_llm(self):
        """有效内容应通过 LLM 提取并记录"""
        mock_llm = Mock()
        mock_response = Mock()
        mock_response.content = "结论:符合; 物理安全total_v1=符合"
        mock_llm.invoke.return_value = mock_response
        
        with patch.object(ConsistencyMemory, '_init_llm', return_value=mock_llm):
            memory = ConsistencyMemory()
            memory.add("4.1.1", {"total_v1": "符合", "total_v2": "不符合"})
            
            assert len(memory) == 1
            data = memory.to_dict()
            assert "4.1.1" in data
            assert "符合" in data["4.1.1"]
    
    def test_add_with_new_format_content(self):
        """测试新代码格式的内容（如 total_v1）"""
        mock_llm = Mock()
        mock_response = Mock()
        mock_response.content = "结论:部分符合; total_v1=不符合,total_v2=符合,total_v3=不符合"
        mock_llm.invoke.return_value = mock_response
        
        with patch.object(ConsistencyMemory, '_init_llm', return_value=mock_llm):
            memory = ConsistencyMemory()
            test_content = {
                "var_4_1_1_1_table_1": {
                    "rooms": [{"idx": 1, "name": "机房", "v1": "不符合", "v2": "符合"}],
                    "total_v1": "不符合",
                    "total_v2": "符合",
                    "total_v3": "不符合"
                }
            }
            memory.add("section_4_1_1_1", test_content)
            
            assert len(memory) == 1
            data = memory.to_dict()
            assert "section_4_1_1_1" in data


class TestConsistencyMemorySerialization:
    """测试序列化/反序列化"""
    
    def test_to_dict(self):
        """to_dict 应返回字典副本"""
        with patch.object(ConsistencyMemory, '_init_llm', return_value=Mock()):
            original = {"4.1.1": "结论:符合"}
            memory = ConsistencyMemory(original)
            
            result = memory.to_dict()
            assert result == original
            assert result is not original  # 应是副本
    
    def test_from_dict(self):
        """from_dict 应正确反序列化"""
        with patch.object(ConsistencyMemory, '_init_llm', return_value=Mock()):
            data = {"4.1.1": "结论:符合"}
            memory = ConsistencyMemory.from_dict(data)
            
            assert len(memory) == 1
            assert memory.to_dict() == data
    
    def test_from_dict_with_none(self):
        """from_dict 处理 None"""
        with patch.object(ConsistencyMemory, '_init_llm', return_value=Mock()):
            memory = ConsistencyMemory.from_dict(None)
            assert len(memory) == 0


class TestConsistencyMemoryClear:
    """测试 clear 方法"""
    
    def test_clear_memory(self):
        """clear 应清空所有记忆"""
        with patch.object(ConsistencyMemory, '_init_llm', return_value=Mock()):
            memory = ConsistencyMemory({"4.1.1": "结论:符合", "4.1.2": "结论:不符合"})
            assert len(memory) == 2
            
            memory.clear()
            assert len(memory) == 0
            assert not memory


class TestIntegration:
    """集成测试（Mock LLM）"""
    
    def test_memory_workflow(self):
        """测试完整工作流程"""
        mock_llm = Mock()
        
        # 模拟两次 LLM 调用
        mock_llm.invoke.side_effect = [
            Mock(content="结论:符合"),
            Mock(content="结论:不符合; 问题:存储不足")
        ]
        
        with patch.object(ConsistencyMemory, '_init_llm', return_value=mock_llm):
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
