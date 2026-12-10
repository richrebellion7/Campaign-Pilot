# Architecture Decision Records (ADRs)

This file records key technical decisions, alternatives considered, and library API notes encountered while building CampaignPilot.

---

## ADR-001: Pin exact dependency versions and check current APIs
- **Context:** LangChain, LangGraph, and the MCP Python SDK evolve rapidly.
- **Decision:** Exact versions are pinned in `backend/pyproject.toml`. Notable modern API patterns:
  - `langchain-mcp-adapters`: `MultiServerMCPClient` is instantiated directly and `await client.get_tools()` is called without an `async with` context manager.
  - `langchain`: `create_agent` replaces the deprecated `langgraph.prebuilt.create_react_agent` in LangChain v1+.
- **Why:** Prevents breaking upgrades and keeps the repository reproducible for learners.

## ADR-002: Single-purpose module naming
- **Context:** The owner will study the repository line by line.
- **Decision:** Avoid catch-all modules (`utils.py`, `helpers.py`) and keep one-way imports (`api -> services -> agents -> mcp_client -> mcp_servers -> db`).
- **Why:** Makes every file easy to locate and reason about independently.
