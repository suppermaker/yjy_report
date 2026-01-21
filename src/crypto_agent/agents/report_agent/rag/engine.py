"""
RAG 检索引擎模块

提供国标文档检索功能，支持向量检索 + 重排序。
"""

import os
import logging
from typing import Optional

import torch
from langchain_milvus import Milvus

# 使用项目统一的模型
from crypto_agent.models.embedding import qwen3_embedding_0___6b
from crypto_agent.models.rerank import qwen3_reranker_0___6b

logger = logging.getLogger(__name__)

os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com/'

# 配置
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
MILVUS_URI = os.path.join(CURRENT_DIR, "milvus_report.db")
COLLECTION_NAME = "report_standard_collection"

# 延迟初始化向量数据库（避免导入时就加载）
_vector_db: Optional[Milvus] = None


def _get_vector_db() -> Milvus:
    """获取向量数据库实例（延迟加载）"""
    global _vector_db
    if _vector_db is None:
        try:
            _vector_db = Milvus(
                embedding_function=qwen3_embedding_0___6b.model,
                collection_name=COLLECTION_NAME,
                connection_args={"uri": MILVUS_URI},
            )
            logger.info(f"成功连接到向量数据库: {MILVUS_URI}")
        except Exception as e:
            logger.error(f"连接向量数据库失败: {e}")
            raise
    return _vector_db


def search_standard(query: str, top_k: int = 10, rerank_top_k: int = 5) -> str:
    """
    检索国标文档
    
    Args:
        query: 检索关键词/问题
        top_k: 向量检索返回数量
        rerank_top_k: 重排序后返回数量
        
    Returns:
        格式化的检索结果字符串
    """
    logger.info(f"[RAG Engine] 正在向量库检索: '{query[:50]}...'")
    
    try:
        vector_db = _get_vector_db()
        
        # 第一步：向量检索
        retrieved_docs = vector_db.similarity_search(query, k=top_k)
        if not retrieved_docs:
            logger.warning(f"未找到与 '{query}' 相关的文档")
            return f"未找到与「{query}」相关的国标条款。"
        
        # 第二步：重排序
        scored_docs = []
        for doc in retrieved_docs:
            if not doc.page_content.strip():
                continue
            
            try:
                inputs = qwen3_reranker_0___6b.tokenizer(
                    query,
                    doc.page_content,
                    truncation='only_second',
                    max_length=4096,
                    padding='max_length',
                    return_tensors="pt"
                )
                # 将输入移到模型设备
                device = qwen3_reranker_0___6b.model.device
                inputs = {k: v.to(device) for k, v in inputs.items()}
                
                with torch.no_grad():
                    outputs = qwen3_reranker_0___6b.model(**inputs)
                    score = outputs.logits[0, -1, 0].item()
                
                scored_docs.append((score, doc))
            except Exception as e:
                logger.warning(f"重排序失败: {e}")
                scored_docs.append((0, doc))
        
        # 按分数排序
        scored_docs.sort(key=lambda x: x[0], reverse=True)
        top_docs = [doc for (score, doc) in scored_docs[:rerank_top_k]]
        
        # 格式化输出
        result_parts = [f"【检索到 {len(top_docs)} 条相关国标条款】\n"]
        for i, doc in enumerate(top_docs, 1):
            source = doc.metadata.get("source", "未知来源")
            content = doc.page_content.strip()
            # 限制单条内容长度
            if len(content) > 500:
                content = content[:500] + "..."
            result_parts.append(f"[{i}] 来源: {source}\n{content}\n")
        
        return "\n".join(result_parts)
        
    except Exception as e:
        logger.error(f"检索过程中出错: {e}")
        return f"检索出错: {str(e)}"


def mock_search_standard(query: str) -> str:
    """
    [兼容旧接口] 模拟检索国标
    
    实际调用 search_standard 进行真实检索。
    """
    return search_standard(query, top_k=10, rerank_top_k=3)


# 便捷别名
recall = search_standard


if __name__ == "__main__":
    # 测试检索
    test_query = "物理和环境安全 身份鉴别"
    print(f"测试查询: {test_query}")
    print("-" * 50)
    result = search_standard(test_query)
    print(result)
