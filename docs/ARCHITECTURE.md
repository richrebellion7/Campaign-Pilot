# CampaignPilot Architecture

CampaignPilot is an agentic AI analyst for digital-marketing agencies built around strict separation of concerns, deterministic tool math, and human-in-the-loop safety.

## Component diagram

```
  Next.js UI (frontend/src/app/)
     │  HTTP / SSE (POST /api/chat, REST /api/*)
     ▼
  FastAPI Backend (backend/app/main.py → backend/app/api/)
     ├── Services (approval_service, report_service, csv_import_service, run_recorder)
     ├── Weekly Scheduler (weekly_report_scheduler.py via APScheduler)
     └── LangGraph Orchestrator (backend/app/agents/orchestrator.py)
            ├── intent_classifier.py (routes to analyst | recommender | reporter | refuse)
            ├── analyst_agent.py      ──► ads_data, memory
            ├── recommender_agent.py  ──► ads_data, memory, actions
            └── reporter_agent.py     ──► reporting, ads_data, memory
                   │ stdio MCP calls via mcp_tool_loader.py (MultiServerMCPClient)
     ┌─────────────┼──────────────┬──────────────┐
     ▼             ▼              ▼              ▼
ads_data_server  memory_server  actions_server  reporting_server
     │             │              │              │
     ▼             ▼              ▼              ▼
PostgreSQL       FAISS +       PostgreSQL     PostgreSQL +
(readonly_agent  sentence-     (proposed_     Slack webhook /
 views only)     transformers)  actions)      outbox/
```

## How MCP decouples data from agents

Agents never import SQLAlchemy, FAISS, or `httpx` directly. Instead, `mcp_tool_loader.py` spawns isolated FastMCP servers over `stdio` and loads only the tools permitted for that agent's role (`ROLE_SERVER_ALLOWLIST`). This means:
- **Least privilege:** Only `recommender_agent` can call `propose_action`; no agent has any tool that modifies budgets or executes non-SELECT SQL.
- **Testability:** Every MCP server can be run and inspected standalone (`python -m app.mcp_servers.ads_data_server`) or swapped to another transport later without rewriting agent prompts or graph logic.

## Dependency direction

All Python imports flow strictly downward:
`api -> services -> agents -> mcp_client -> mcp_servers -> db / memory / llm`

Nothing in a lower layer imports from a higher layer.

## Security model (defense in depth)

1. **Read-only SQL guard (`sql_guard.py` + `readonly_role.sql`):**
   - `sqlglot` lexer blocks SQL comments (`--`, `/* */`) and multi-statement `;` smuggling.
   - AST traversal rejects DDL/DML/locking nodes, blocks dangerous functions (`pg_sleep`, `pg_read_file`, `dblink`, `current_version`), and restricts table references to `v_campaigns` and `v_daily_metrics`.
   - Query row count is clamped to `SQL_ROW_LIMIT` (500) and executed under `readonly_agent` with `statement_timeout = SQL_TIMEOUT_MS`.
2. **Untrusted-data boundary (`untrusted_data.py`):**
   - Tool results (including `campaigns.notes`) are wrapped in `<untrusted_tool_data>` tags before entering model context, and suspected injection phrases are surfaced into `AgentAnswer.caveats`.
3. **Human approval gate (`actions_server.py` + `approval_service.py`):**
   - Agents can only create `pending` rows within `±MAX_BUDGET_CHANGE_PCT` (30%), with mandatory `evidence`, and cannot scale campaigns showing 0 conversions over 10 days (S2).
   - Only human API calls to `POST /api/actions/{id}/approve` mutate budgets and log to `action_audit_log`.
4. **Execution caps (`run_limits.py`):**
   - `AGENT_MAX_STEPS` (8), `AGENT_TIMEOUT_SECONDS` (60s), and `AGENT_MAX_TOKENS` (16,000) prevent runaway loops.
