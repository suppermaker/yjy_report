import os
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_milvus import Milvus
from langchain_text_splitters import MarkdownHeaderTextSplitter

from sentence_transformers import SentenceTransformer   # 直接拿底层接口
from accelerate import Accelerator
import torch
import gc
from dotenv import load_dotenv
from models.embedding import qwen3_embedding_0___6b

load_dotenv()
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com/'
# 设置PyTorch内存管理优化
os.environ['PYTORCH_CUDA_ALLOC_CONF'] = 'expandable_segments:True'

accelerator = Accelerator()                            # 1. 初始化 DDP
local_rank = accelerator.local_process_index
torch.cuda.set_device(local_rank)

# 清理显存
torch.cuda.empty_cache()
gc.collect()

embeddings = qwen3_embedding_0___6b.model

md_folder_path = os.path.join(os.path.dirname(__file__), "doc", "deepwiki")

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
md_files = []

for root, _, files in os.walk(md_folder_path):
    for file in files:
        if file.endswith(".md"):
            md_files.append(file)
            file_path = os.path.join(root, file)

            with open(file_path, "r", encoding="utf-8") as f:
                markdown_content = f.read()

            docs = markdown_splitter.split_text(markdown_content)

            for doc in docs:
                #print(doc)
                # 确保所有必需的metadata字段都存在且为字符串
                doc.metadata["source"] = file_path
                
                # 修复Header1字段
                if "Header1" not in doc.metadata or doc.metadata["Header1"] is None:
                    doc.metadata["Header1"] = ""
                    #print("no header1")
                    #print(doc)
                else:
                    # 确保是字符串类型
                    doc.metadata["Header1"] = str(doc.metadata["Header1"])
                
                # 修复Header2字段  
                if "Header2" not in doc.metadata or doc.metadata["Header2"] is None:
                    doc.metadata["Header2"] = ""
                    #print("no header2")
                    #print(doc)
                else:
                    # 确保是字符串类型
                    doc.metadata["Header2"] = str(doc.metadata["Header2"])

            all_docs.extend(docs)

URI = os.environ["MILVUS_URI"]

if all_docs:
    # 进一步减小批次大小以避免显存不足
    BATCH_SIZE = 5  # 从20减少到5，如果还是爆显存可以进一步减少到2或3
    
    total_docs = len(all_docs)
    total_files = len(md_files)
    
    print(f"总共需要处理 {total_docs} 个文档块，来自 {total_files} 个文件")
    print(f"将分 {(total_docs + BATCH_SIZE - 1) // BATCH_SIZE} 个批次处理，每批次 {BATCH_SIZE} 个文档")
    
    # 调试：检查前几个文档的metadata
    print("\n前3个文档的metadata:")
    for i, doc in enumerate(all_docs[:3]):
        print(f"文档 {i+1}: Header1='{doc.metadata.get('Header1', 'MISSING')}' (type: {type(doc.metadata.get('Header1'))})")
        print(f"文档 {i+1}: Header2='{doc.metadata.get('Header2', 'MISSING')}' (type: {type(doc.metadata.get('Header2'))})")
    
    vector_store = None
    successful_docs = 0
    
    # 分批处理文档
    for i in range(0, total_docs, BATCH_SIZE):
        batch_docs = all_docs[i:i + BATCH_SIZE]
        batch_num = (i // BATCH_SIZE) + 1
        total_batches = (total_docs + BATCH_SIZE - 1) // BATCH_SIZE
        
        print(f"\n正在处理第 {batch_num}/{total_batches} 批次，包含 {len(batch_docs)} 个文档...")
        
        # 在每批次开始前检查metadata
        for j, doc in enumerate(batch_docs):
            h1 = doc.metadata.get('Header1')
            h2 = doc.metadata.get('Header2') 
            if h1 is None or h2 is None:
                print(f"警告：文档 {i+j+1} 有None值: Header1={h1}, Header2={h2}")
                # 强制修复None值
                if h1 is None:
                    doc.metadata['Header1'] = ""
                if h2 is None:
                    doc.metadata['Header2'] = ""
        
        # 在每批次开始前清理显存
        torch.cuda.empty_cache()
        gc.collect()
        
        try:
            if vector_store is None:
                # 第一批：创建新的collection
                vector_store = Milvus.from_documents(
                    documents=batch_docs,
                    embedding=embeddings,
                    collection_name="dp",
                    connection_args={"uri": URI},
                )
                print(f"✓ 成功创建collection并写入第 {batch_num} 批次的 {len(batch_docs)} 个文档")
                successful_docs += len(batch_docs)
            else:
                # 后续批次：添加到已有collection
                vector_store.add_documents(batch_docs)
                print(f"✓ 成功添加第 {batch_num} 批次的 {len(batch_docs)} 个文档")
                successful_docs += len(batch_docs)
            
            # 在每批次结束后再次清理显存
            torch.cuda.empty_cache()
            gc.collect()
            
        except Exception as e:
            print(f"✗ 处理第 {batch_num} 批次时出错: {str(e)}")
            
            # 如果是字段类型错误，尝试修复并重试
            if "expects string input" in str(e):
                print("尝试修复字段类型问题...")
                for doc in batch_docs:
                    for key in ['Header1', 'Header2']:
                        if key in doc.metadata:
                            if doc.metadata[key] is None:
                                doc.metadata[key] = ""
                            else:
                                doc.metadata[key] = str(doc.metadata[key])
                
                # 重试
                try:
                    if vector_store is None:
                        vector_store = Milvus.from_documents(
                            documents=batch_docs,
                            embedding=embeddings,
                            collection_name="dp",
                            connection_args={"uri": URI},
                        )
                        print(f"✓ 修复后成功创建collection并写入第 {batch_num} 批次的 {len(batch_docs)} 个文档")
                        successful_docs += len(batch_docs)
                    else:
                        vector_store.add_documents(batch_docs)
                        print(f"✓ 修复后成功添加第 {batch_num} 批次的 {len(batch_docs)} 个文档")
                        successful_docs += len(batch_docs)
                except Exception as e2:
                    print(f"✗ 修复后仍然失败: {str(e2)}")
            
            # 尝试进一步清理显存后继续
            torch.cuda.empty_cache()
            gc.collect()
            continue
    
    print(f"\n🎉 成功将 {successful_docs}/{total_docs} 个文档块从 {total_files} 个文件分批存入Milvus")
    
    # 显示最终显存使用情况
    if torch.cuda.is_available():
        print(f"显存使用情况: {torch.cuda.memory_allocated()/1024**3:.2f}GB / {torch.cuda.max_memory_allocated()/1024**3:.2f}GB")
    
else:
    print("未找到任何Markdown文件")

# 最终清理
torch.cuda.empty_cache()
gc.collect()
