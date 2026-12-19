from langchain.agents import create_agent

from crypto_agent_domain.report.integrations import build_default_report_client_provider

from .prompts import QA_SYSTEM_PROMPT
from .tools import finish, lookup_problem_by_id, search_qa_knowledge

qa = create_agent(
    model=build_default_report_client_provider().build_qa_llm(),
    tools=[lookup_problem_by_id, search_qa_knowledge, finish],
    system_prompt=QA_SYSTEM_PROMPT,
)

# Backward compatibility
agent = qa
