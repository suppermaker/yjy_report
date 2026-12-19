# REPORT Agent

密评报告生成专家。

## Production Entry

当前生产入口为：

```text
REPORTAgent -> orchestration -> workflows/report_lifecycle | workflows/image | workflows/qa_problem
```

- `agent.py` 只负责装配顶层 `StateGraph`，对外 Agent 名称和顶层节点名保持不变。
- `orchestration/` 负责顶层调度、route tools、路由 prompt 和报告状态门禁。
- `workflows/report_lifecycle/` 负责报告材料提取、生成、渲染、审核和发布生命周期。
- `domain/` 放报告领域模型、规则、纯算法和 prompt/template 资产加载。
- `capabilities/` 放可注册工具能力的工具壳和 Pydantic I/O。
- `integrations/` 放外部 client、runtime provider 和 LLM retry。
- `assets/prompts/` 与 `assets/templates/` 是运行时 prompt 和 docx 模板的唯一包内资产来源。

## Compatibility

`workflows/orchestrator` 旧 Python 路径已删除；报告生命周期唯一入口是 `workflows/report_lifecycle`。`tools/report_tools`、`tools/runtime` 和 `routing` 仍仅作为 re-export 兼容入口保留，内部实现不依赖这些旧路径，也不做旧路径资源 fallback。

## Development

```bash
uv run pytest packages/domain/report/tests -q
uv build --package crypto-agent-report
```

## 本地 vLLM

Report 默认使用 `http://127.0.0.1:8000/v1` 的 `Qwen3.8-27B-FP8`（文本、视觉、工具调用），以及 `http://127.0.0.1:8001/v1` 的 `Qwen3-Embedding-0.6B`（文档及 QA 向量）。27B 服务须开启 `--enable-auto-tool-choice --tool-call-parser qwen3_coder`。同机运行时无需云端密钥；容器内运行需让这两个地址指向宿主机，或使用宿主机网络。

可用 `REPORT_LLM_BASE_URL`、`REPORT_LLM_MODEL`、`REPORT_LLM_API_KEY` 和 `REPORT_EMBEDDING_BASE_URL`、`REPORT_EMBEDDING_MODEL`、`REPORT_EMBEDDING_API_KEY` 显式覆盖。旧部署如残留 `REPORT_*_LLM_MODEL` 阶段级覆盖，也要清除或更新。

QA 默认读取新的本地 Milvus 索引。切换向量模型后不要复用旧索引：在仓库根目录执行 `uv run python scripts/data_pipelines/report_qa/qa_ingest.py`。之前的报告材料如需向量检索，也需要重新向量化。
