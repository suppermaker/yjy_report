import os

from langchain_milvus import Milvus
from langchain_text_splitters import MarkdownHeaderTextSplitter

from models.embedding.qwen3_embedding_0___6b import model as embeddings

md_folder_path = os.path.join(os.path.dirname(__file__), "doc")

# 定义如何分割Markdown文档
headers_to_split_on = [
    ("#", "Header1"),
    ("##", "Header2"),
]
markdown_splitter = MarkdownHeaderTextSplitter(
    headers_to_split_on=headers_to_split_on, strip_headers=False
)

all_docs = []

for root, _, files in os.walk(md_folder_path):
    for file in files:
        if file.endswith(".md"):
            file_path = os.path.join(root, file)

            with open(file_path, "r", encoding="utf-8") as f:
                markdown_content = f.read()

            docs = markdown_splitter.split_text(markdown_content)

            for doc in docs:
                doc.metadata["source"] = file_path
                if "Header1" not in doc.metadata:
                    doc.metadata["Header1"] = ""
                if "Header2" not in doc.metadata:
                    doc.metadata["Header2"] = ""


            all_docs.extend(docs)

# print(f"找到 {len(all_docs)} 个文档块，来自 {len(files)} 个文件")

URI = os.environ["MILVUS_URI"]

vector_store = Milvus(
    embedding_function=embeddings,
    collection_name="pqc",
    connection_args={"uri": URI},
)

if all_docs:
    batch_size = 8
    for i in range(0, len(all_docs), batch_size):
        batch = all_docs[i:i+batch_size]
        vector_store.add_documents(batch)
        print(f"已存入 {i + len(batch)} / {len(all_docs)} 个文档块")
    print(f"成功将 {len(all_docs)} 个文档块从 {len(files)} 个文件存入Milvus")
else:
    print("未找到任何Markdown文件")
