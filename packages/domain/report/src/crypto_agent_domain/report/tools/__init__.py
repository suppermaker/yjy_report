from .base import (
    BuiltTool,
    PermissionResult,
    Tool,
    ToolDef,
    ToolResult,
    ValidationResult,
    build_tool,
)
from .core import (
    BaseTool,
    ContextProvider,
    DefaultOrchestratorContextProvider,
    ExecutedToolCall,
    FileDescriptor,
    ResolvedFileContent,
    ToolExecutionContext,
    ToolExecutor,
    ToolExposure,
    ToolExecutionError,
    ToolNotFoundError,
    ToolPermissionError,
    ToolRegistry,
    ToolRegistrationError,
    ToolValidationError,
)
from .sessions import FileSessionStore, ToolSessionStore, build_report_image_session_store

_CAPABILITY_EXPORTS = {
    "AttachmentInfoInput",
    "AttachmentInfoOutput",
    "AttachmentInfoTool",
    "AttachmentInfoToolClass",
    "CoreInfoChapterMapInput",
    "CoreInfoChapterMapOutput",
    "CoreInfoChapterMapTool",
    "CoreInfoChapterMapToolClass",
    "DependencyContextInput",
    "DependencyContextOutput",
    "DependencyContextTool",
    "DependencyContextToolClass",
    "DocumentEmbeddingFailure",
    "DocumentEmbeddingInput",
    "DocumentEmbeddingOutput",
    "DocumentEmbeddingTool",
    "DocumentEmbeddingToolClass",
    "ImageSessionReadInput",
    "ImageSessionReadOutput",
    "ImageSessionReadTool",
    "ImageSessionReadToolClass",
    "KnowledgeGraphExtractInput",
    "KnowledgeGraphExtractIssue",
    "KnowledgeGraphExtractOutput",
    "KnowledgeGraphExtractTool",
    "KnowledgeGraphExtractToolClass",
    "KnowledgeGraphTool",
    "KnowledgeGraphToolClass",
    "KnowledgeGraphToolInput",
    "KnowledgeGraphToolOutput",
    "ScoreSummaryInput",
    "ScoreSummaryOutput",
    "ScoreSummaryTool",
    "ScoreSummaryToolClass",
    "StructuredInfoExtractInput",
    "StructuredInfoExtractOutput",
    "StructuredInfoExtractTool",
    "StructuredInfoExtractToolClass",
    "StructuredInfoIssue",
    "StructuredPromptSpec",
    "WriterArtifactStoreInput",
    "WriterArtifactStoreOutput",
    "WriterArtifactStoreTool",
    "WriterArtifactStoreToolClass",
}
_INTEGRATION_EXPORTS = {
    "ChatModelSpec",
    "DASHSCOPE_OPENAI_CLIENT",
    "DASHSCOPE_EMBEDDING_MODEL",
    "EmbeddingModelSpec",
    "MilvusVectorStoreSpec",
    "OpenAICompatibleSpec",
    "PREPROCESSOR_CHAT_MODEL",
    "REPORT_MILVUS_VECTOR_STORE",
    "WRITER_CHAT_MODEL",
    "ReportClientProvider",
    "ReportHttpClient",
    "ReportVectorStoreRuntime",
    "build_default_report_client_provider",
}
_REGISTRY_EXPORTS = {
    "build_default_tool_registry",
    "build_material_tool_registry",
    "build_orchestrator_public_tool_registry",
    "build_writer_tool_registry",
}
_AGENT_TOOL_EXPORTS = {"ImageAgentInput", "ImageAgentOutput", "ImageAgentTool", "ImageAgentToolClass"}
_FILE_TOOL_EXPORTS = {"FileReadInput", "FileReadOutput", "FileReadTool", "FileReadToolClass"}
_ADAPTER_EXPORTS = {"OrchestratorToolAdapter"}


def __getattr__(name: str):
    if name in _CAPABILITY_EXPORTS:
        from crypto_agent_domain.report import capabilities

        return getattr(capabilities, name)
    if name in _INTEGRATION_EXPORTS:
        from crypto_agent_domain.report import integrations

        return getattr(integrations, name)
    if name in _REGISTRY_EXPORTS:
        from . import registries

        return getattr(registries, name)
    if name in _AGENT_TOOL_EXPORTS:
        from . import agent_tools

        return getattr(agent_tools, name)
    if name in _FILE_TOOL_EXPORTS:
        from . import file_tools

        return getattr(file_tools, name)
    if name in _ADAPTER_EXPORTS:
        from .adapters import OrchestratorToolAdapter

        return OrchestratorToolAdapter
    if name == "build_default_orchestrator_adapter":
        return build_default_orchestrator_adapter
    raise AttributeError(name)


def build_default_orchestrator_adapter():
    from .adapters import OrchestratorToolAdapter
    from .registries import build_default_tool_registry

    registry = build_default_tool_registry()
    executor = ToolExecutor(registry)
    return OrchestratorToolAdapter(executor, session_store=build_report_image_session_store())


__all__ = [
    "BaseTool",
    "Tool",
    "ToolDef",
    "BuiltTool",
    "ToolResult",
    "ValidationResult",
    "PermissionResult",
    "build_tool",
    "ContextProvider",
    "DefaultOrchestratorContextProvider",
    "ExecutedToolCall",
    "FileDescriptor",
    "ResolvedFileContent",
    "ToolExecutionContext",
    "ToolExecutor",
    "ToolExposure",
    "ToolExecutionError",
    "ToolNotFoundError",
    "ToolPermissionError",
    "ToolRegistry",
    "ToolRegistrationError",
    "ToolSessionStore",
    "ToolValidationError",
    "FileSessionStore",
    "build_report_image_session_store",
    "build_default_orchestrator_adapter",
    *_ADAPTER_EXPORTS,
    *_AGENT_TOOL_EXPORTS,
    *_FILE_TOOL_EXPORTS,
    *_CAPABILITY_EXPORTS,
    *_INTEGRATION_EXPORTS,
    *_REGISTRY_EXPORTS,
]
