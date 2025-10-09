import os

import torch
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL_PATH = os.getenv("MODEL_PATH", 'workspace/model_cache') + '/qwen/Qwen3-Reranker-0___6B'

model = AutoModelForCausalLM.from_pretrained(
    MODEL_PATH,
    device_map="npu" if torch.npu.is_available() else "cpu",
    local_files_only=True,
    torch_dtype=torch.float16
).eval()

tokenizer = AutoTokenizer.from_pretrained(
    MODEL_PATH,
    padding_side="right",
    local_files_only=True,
    pad_token="<|endoftext|>"
)

