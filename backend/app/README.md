# backend/app

Core FastAPI application, LangGraph agents, MCP tool servers, LLM providers, database models, and services.
Follows a strict one-way dependency flow: `api -> services -> agents -> mcp_client -> mcp_servers -> db/memory/llm`.
