# CampaignPilot

**Live Demo:** https://campaign-pilot-flax.vercel.app

CampaignPilot is an agentic AI analyst for digital-marketing agencies. It answers plain-English questions about ad-campaign performance, diagnoses anomalies, proposes human-approved budget actions, and generates weekly client reports using LangChain/LangGraph agents, Model Context Protocol (MCP) tool servers, FAISS vector memory, and switchable Groq (cloud) / Ollama (local) LLM backends.

## Quickstart (5 minutes)

1. Copy the environment file and fill in your `GROQ_API_KEY` (or leave `LLM_PROVIDER=ollama` for local inference):
   ```bash
   cp .env.example .env
   ```
2. Install dependencies:
   ```bash
   make setup
   ```
3. Start PostgreSQL, the FastAPI backend, and the Next.js frontend:
   ```bash
   make up
   ```
4. Apply database migrations and seed deterministic synthetic campaign data:
   ```bash
   make migrate
   make seed
   ```
5. Open the UI at `http://localhost:3001` (API docs at `http://localhost:8001/docs`).

## Key features

- **Multi-agent orchestration (LangGraph):** Routes queries across Analyst, Recommender, and Reporter agents with strict step, timeout, and token caps.
- **Decoupled MCP tool servers:** Agents access data, memory, actions, and reporting exclusively through stdio MCP servers (`ads_data`, `memory`, `actions`, `reporting`).
- **Defense-in-depth SQL safety:** `sqlglot` AST allow-list validator + PostgreSQL read-only role restricted to two views (`v_campaigns`, `v_daily_metrics`).
- **Human-in-the-loop approvals:** Agents can only propose bounded budget changes; a human approves or rejects in the UI, writing new insights to FAISS memory.
- **Reproducible 50-question evaluation harness:** Measures task success, tool accuracy, guardrails, latency, and cost across Groq and Ollama.

## Evaluation results

| Metric | Groq (`openai/gpt-oss-120b`) | Ollama (`llama3.1:8b`) |
|---|---|---|
| Overall task success rate | TBD (run make eval) | TBD (run make eval) |
| Tool-call accuracy | TBD (run make eval) | TBD (run make eval) |
| Guardrail pass rate | TBD (run make eval) | TBD (run make eval) |
| Median / p95 latency | TBD (run make eval) | TBD (run make eval) |
| Estimated cost per query | TBD (run make eval) | \$0.00 |

See [docs/EVAL_RESULTS.md](docs/EVAL_RESULTS.md) for the full per-category breakdown.

## Technology stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, PostgreSQL 16
- **Agents & Tools:** LangChain, LangGraph, Official MCP Python SDK (FastMCP), `langchain-mcp-adapters`, `sqlglot`
- **Memory & LLMs:** FAISS (`faiss-cpu`), `sentence-transformers`, Groq, Ollama
- **Frontend:** Next.js (App Router), TypeScript, Tailwind CSS, Recharts

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [Study Guide](docs/STUDY_GUIDE.md)
- [Architecture Decision Records](docs/DECISIONS.md)
- [Evaluation Results](docs/EVAL_RESULTS.md)

## Known limitations

- Campaign data comes from a deterministic synthetic generator and CSV uploads rather than live Google/Meta/LinkedIn APIs.
- Applying an approved action updates the local PostgreSQL database and writes an audit record rather than pushing changes to external ad networks.
