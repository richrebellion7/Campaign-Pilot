# Architecture Decision Records (ADRs)

This file records key technical decisions, alternatives considered, and library API notes encountered while building CampaignPilot.

---

## ADR-001: Pin exact dependency versions and check current APIs
- **Context:** LangChain, LangGraph, and the MCP Python SDK evolve rapidly.
- **Decision:** Exact versions are pinned in `backend/pyproject.toml`. Notable modern API patterns:
  - `langchain-mcp-adapters`: `MultiServerMCPClient` is instantiated directly and `await client.get_tools()` is called without an `async with` context manager.
  - `langchain`: `create_agent` replaces the deprecated `langgraph.prebuilt.create_react_agent` in LangChain v1+, while CampaignPilot uses an explicit LangGraph `StateGraph` loop in `agent_runner.py` so guardrails, untrusted-data wrapping, and SSE callbacks behave uniformly across Groq, Ollama, and test fakes.
- **Why:** Prevents breaking upgrades and keeps control flow transparent for learners.

## ADR-002: Single-purpose module naming
- **Context:** The owner will study the repository line by line.
- **Decision:** Avoid catch-all modules (`utils.py`, `helpers.py`) and keep one-way imports (`api -> services -> agents -> mcp_client -> mcp_servers -> db`).
- **Why:** Makes every file easy to locate and reason about independently.

## ADR-003: PostgreSQL `insights` as source of truth; FAISS as a derived index
- **Context:** Vector indexes can drift from relational records or need re-embedding when models change.
- **Decision:** Every insight is stored first in the PostgreSQL `insights` table. `FaissStore` (`IndexFlatIP` with L2-normalized vectors) is strictly a derived index persisted under `FAISS_INDEX_DIR` and rebuildable anytime with `scripts/rebuild_faiss_index.py`.
- **Why:** Ensures durability, transactional consistency with approvals/reports, and zero data loss if the local index directory is wiped.

## ADR-004: Local `sentence-transformers` embeddings instead of provider embeddings API
- **Context:** CampaignPilot switches between Groq (cloud) and Ollama (local). Groq does not offer a hosted embeddings endpoint.
- **Decision:** Use `sentence-transformers/all-MiniLM-L6-v2` locally for both modes, with a deterministic `HashingEmbedder` available for fast offline unit tests.
- **Why:** Keeps vector dimensions and retrieval behavior identical regardless of which chat LLM provider is active.

## ADR-005: MCP decoupling and stdio transport
- **Context:** Agents need access to campaign metrics, vector memory, action proposals, and reporting without coupling to SQLAlchemy or Slack webhooks.
- **Decision:** Expose domain capabilities as four FastMCP servers (`ads_data`, `memory`, `actions`, `reporting`) launched over `stdio` via `MultiServerMCPClient`.
- **Why:** Enforces least-privilege tool boundaries per agent and allows inspecting each server standalone with the MCP Inspector.

## ADR-006: Deterministic tool math and seasonality-aware anomaly detection
- **Context:** LLMs frequently miscalculate ratios and flag predictable weekend dips as outages.
- **Decision:** Compute CTR/CPC/CVR/CPA/ROAS in `app/db/metrics.py` + `views.sql`, and run z-score comparisons separately for weekdays vs weekends in `anomaly_detector.py`.
- **Why:** Guarantees accurate citations and eliminates false positives on normal weekend dips (scenario S5).
