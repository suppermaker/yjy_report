import os
import uuid
from langchain_milvus import Milvus
from langchain_community.embeddings import DashScopeEmbeddings
from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
embeddings = DashScopeEmbeddings(
    model="text-embedding-v3",
    dashscope_api_key="sk-a628de6cb26f4fc08f173b87702c9009"
)
def embedding(content: str):
    # 初始化并创建本地 Milvus 向量库
    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=100,       # 每个切片大约 500 字符
        chunk_overlap=30,     # 切片之间重叠 50 字符
        separators=["\n\n", "\n", "。", "！", "，", ""] # 优先按段落切，不行再按句切
    )
    chunks = text_splitter.split_text(content)
    uid = uuid.uuid4().hex[:12]
    vector_db = Milvus.from_texts(
        texts=chunks,
        embedding=embeddings,
        connection_args={"uri": f"milvus_{uid}.db"},
        collection_name="security_knowledge",
        drop_old=True, 
    )
    return f"milvus_{uid}.db"
def query(uri: str, query: str, k = 3):
    vector_db = Milvus(
        embedding_function=embeddings,
        connection_args={"uri": uri},
        collection_name="security_knowledge",
    )
    results = vector_db.similarity_search_with_score(query, k)
    # 4展示结果
    # print("\n检索结果")
    # for doc, score in results:
    #     print(f"[Score: {score:.4f}] 内容: {doc.page_content}")
    return results
if __name__ == "__main__":
    flag = input("1. embedding; 2. query")
    if flag == "1":
        text = input("向量化数据：")
        embedding(text)
    else:
        uri = input("向量库地址：")
        q = input("查询条件：")
        print(query(uri, q))
        # query(q)