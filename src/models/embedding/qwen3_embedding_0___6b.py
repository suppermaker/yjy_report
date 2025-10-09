import os

import torch
from langchain_huggingface import HuggingFaceEmbeddings

MODEL_PATH = os.getenv("MODEL_PATH", 'workspace/model_cache') + '/qwen/Qwen3-Embedding-0___6B'

model = HuggingFaceEmbeddings(
    model_name=MODEL_PATH,
    model_kwargs={"device": "npu" if torch.npu.is_available() else "cpu"},
    encode_kwargs={"normalize_embeddings": False}
)