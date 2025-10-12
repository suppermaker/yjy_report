import os

from langchain_huggingface import HuggingFaceEmbeddings
from langchain_milvus import Milvus
from langchain_text_splitters import MarkdownHeaderTextSplitter
from models.embedding import qwen3_embedding_0___6b

os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com/'

embeddings = qwen3_embedding_0___6b.model
md_folder_path = os.path.join(os.path.dirname(__file__), "doc")

# 定义如何分割Markdown文档
headers_to_split_on = [
    ("#", "Header1"),
    ("##", "Header2"),
]
markdown_splitter = MarkdownHeaderTextSplitter(
    headers_to_split_on=headers_to_split_on,
    strip_headers=False
)

all_docs = []
processed_files = 0

for root, _, files in os.walk(md_folder_path):
    for file in files:
        if file.endswith(".md"):
            file_path = os.path.join(root, file)
            processed_files += 1

            with open(file_path, "r", encoding="utf-8") as f:
                markdown_content = f.read()

            docs = markdown_splitter.split_text(markdown_content)

            for doc in docs:
                doc.metadata["source"] = file_path

            all_docs.extend(docs)

URI = os.environ["MILVUS_URI"]

if all_docs:
    vector_store = Milvus.from_documents(
        documents=all_docs,
        embedding=embeddings,
        collection_name="tc",
        connection_args={"uri": URI},
    )
    print(f"成功将 {len(all_docs)} 个文档块从 {processed_files} 个文件存入Milvus")
else:
    print("未找到任何Markdown文件")