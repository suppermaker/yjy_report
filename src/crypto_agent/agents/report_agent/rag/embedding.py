"""
RAG 文档嵌入模块

将 doc/ 目录下的 Markdown 文档分割并存入 Milvus 向量数据库。
运行此脚本以初始化或更新向量库。
"""

import os
import logging

from langchain_milvus import Milvus
from langchain_text_splitters import MarkdownHeaderTextSplitter

# 使用项目统一的 embedding 模型
from crypto_agent.models.embedding import qwen3_embedding_0___6b

os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com/'

# 配置日志
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 获取当前目录
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
MD_FOLDER_PATH = os.path.join(CURRENT_DIR, "doc")
MILVUS_URI = os.path.join(CURRENT_DIR, "milvus_report.db")
COLLECTION_NAME = "report_standard_collection"

# 定义如何分割 Markdown 文档（按标题层级）
headers_to_split_on = [
    ("#", "Header1"),
    ("##", "Header2"),
    ("###", "Header3"),
]
markdown_splitter = MarkdownHeaderTextSplitter(
    headers_to_split_on=headers_to_split_on,
    strip_headers=False
)


def build_vector_store():
    """构建向量数据库"""
    all_docs = []
    file_count = 0
    
    for root, _, files in os.walk(MD_FOLDER_PATH):
        for file in files:
            if file.endswith(".md"):
                file_path = os.path.join(root, file)
                file_count += 1
                
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        markdown_content = f.read()
                    
                    docs = markdown_splitter.split_text(markdown_content)
                    
                    for doc in docs:
                        doc.metadata["source"] = file
                        doc.metadata["file_path"] = file_path
                    
                    all_docs.extend(docs)
                    logger.info(f"已处理: {file} ({len(docs)} 块)")
                except Exception as e:
                    logger.error(f"处理失败: {file} - {e}")
    
    if all_docs:
        logger.info("正在构建向量库...")
        vector_store = Milvus.from_documents(
            documents=all_docs,
            embedding=qwen3_embedding_0___6b.model,
            collection_name=COLLECTION_NAME,
            connection_args={"uri": MILVUS_URI},
        )
        logger.info(f"成功将 {len(all_docs)} 个文档块从 {file_count} 个文件存入 Milvus")
        logger.info(f"数据库路径: {MILVUS_URI}")
        return vector_store
    else:
        logger.warning("未找到任何 Markdown 文件")
        return None


if __name__ == "__main__":
    print("=" * 50)
    print("Report Agent RAG 向量库构建")
    print("=" * 50)
    print(f"文档目录: {MD_FOLDER_PATH}")
    print()
    build_vector_store()
