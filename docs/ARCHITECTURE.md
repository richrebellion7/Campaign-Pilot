# CampaignPilot Architecture

> Skeleton created in Milestone M0. Will be expanded as components are implemented across M1–M10.

## System overview

```
Next.js UI (frontend/)
   │ HTTP / SSE
   ▼
FastAPI Backend (backend/app/api/)
   ├── Services (backend/app/services/)
   └── LangGraph Orchestrator (backend/app/agents/)
          │ stdio MCP tool calls (backend/app/mcp_client/)
          ├── ads_data_server  ──► PostgreSQL (readonly_agent role, views only)
          ├── memory_server    ──► FAISS index + sentence-transformers
          ├── actions_server   ──► PostgreSQL (proposed_actions, pending only)
          └── reporting_server ──► PostgreSQL + Slack webhook / outbox/
```

## Dependency direction

All imports flow strictly downward:
`api -> services -> agents -> mcp_client -> mcp_servers -> db / memory / llm`

## Security boundaries

- Read-only SQL validated by `sqlglot` AST allow-list and executed under `readonly_agent`.
- Untrusted DB text wrapped before entering agent prompts.
- No agent tool can apply budget changes; only human-triggered `approval_service` updates budgets.
