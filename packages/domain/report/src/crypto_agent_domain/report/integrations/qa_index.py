"""Report QA index shared by ingestion and retrieval."""

import os

QA_INDEX_FILENAME = "milvus_qwen3_embedding_0_6b.db"
COLLECTION_NAME = os.getenv("REPORT_QA_COLLECTION", "report_qa_qwen3_embedding_0_6b")
