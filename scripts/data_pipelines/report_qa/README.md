# report_qa 数据入库

此目录用于存放密评知识库（题库 + 流程/标准规范文档）的入库脚本与原始数据。

默认数据目录：
- `scripts/data_pipelines/report_qa/docs`

环境变量：
- `REPORT_QA_COLLECTION`: Milvus 集合名（默认 `report_qa_qwen3_embedding_0_6b`）
- `REPORT_QA_VECTOR_STORE_MODE`: `local`（默认）或 `server`
- `REPORT_QA_MILVUS_LOCAL_URI`: 本地 MilvusLite 数据库路径
- `REPORT_QA_MILVUS_DB` / `REPORT_QA_MILVUS_USER` / `REPORT_QA_MILVUS_PWD`: Milvus 认证信息
- `MILVUS_URI`: 仅显式选择 `REPORT_QA_VECTOR_STORE_MODE=server` 时使用
- `REPORT_QA_DROP_OLD`: 设为 `1` 时会先删除同名 collection 再入库

入库内容：
- `tableConvert.com_*.md`：题库题目（结构化字段入库）
- 其他 Markdown：流程/标准/规范知识（按章节切片入库）

示例：
```bash
python scripts/data_pipelines/report_qa/qa_ingest.py
```

说明：
- 本地测试时可将 `REPORT_QA_MILVUS_LOCAL_URI` 指向本地 `.db`，脚本会通过 Milvus Lite 直接打开本地文件。
- 实际部署时会统一执行本目录中的入库脚本，请在每次题库更新后确认脚本可用。
