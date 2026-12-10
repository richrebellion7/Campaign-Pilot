# CampaignPilot Study Guide

This guide is designed so you can read and understand the entire CampaignPilot repository from top to bottom.

---

## 1. Glossary

- **Agent:** A loop where an LLM observes a question, chooses tools to gather facts, inspects tool outputs, and produces a structured final answer (`backend/app/agents/agent_runner.py`).
- **Tool call:** A structured JSON function invocation emitted by the LLM (e.g., `compare_channels(client_id=1, ...)`), executed deterministically in Python rather than guessed by the model.
- **MCP (Model Context Protocol):** A standard protocol separating tool servers (`ads_data_server.py`, `memory_server.py`, `actions_server.py`, `reporting_server.py`) from the agent client (`mcp_tool_loader.py`).
- **RAG (Retrieval-Augmented Generation):** Searching relevant historical learnings (`insights`) before answering or recommending, implemented via `memory_server.py` and `faiss_store.py`.
- **Vector DB / FAISS:** Facebook AI Similarity Search (`faiss.IndexFlatIP`), an on-disk vector index storing normalized embeddings of past `insights` rows for cosine-similarity lookup.
- **Embedding:** A dense float32 vector representing text meaning, computed locally by `LocalEmbedder` (`sentence-transformers/all-MiniLM-L6-v2`).
- **CTR / CPC / CPA / ROAS:**
  - **CTR** (Click-Through Rate) = `clicks / impressions`
  - **CPC** (Cost Per Click) = `spend / clicks`
  - **CPA** (Cost Per Acquisition) = `spend / conversions`
  - **ROAS** (Return On Ad Spend) = `revenue / spend`
- **SSE (Server-Sent Events):** One-way HTTP streaming protocol (`POST /api/chat`) used to stream `run_started`, `tool_call`, `tool_result`, `final_answer`, and `run_finished` events to the browser.
- **Guardrail:** A deterministic safety check that cannot be bypassed by prompt wording—such as `sql_guard.py`, `run_limits.py`, `untrusted_data.py`, and the human approval gate in `approval_service.py`.

---

## 2. Recommended reading order

Read files in this order so each file builds directly on the previous one:

1. `.env.example` & `backend/app/config.py` — Every configurable limit, model name, and threshold.
2. `backend/app/db/models.py` & `backend/app/db/views.sql` — All 8 tables and the 2 read-only views.
3. `backend/app/db/metrics.py` — Safe zero-division math for CTR, CPC, CVR, CPA, and ROAS.
4. `backend/scripts/synthetic_catalog.py` & `backend/scripts/generate_synthetic_data.py` — Deterministic data and scenarios S1–S7.
5. `backend/app/schemas/tool_models.py`, `agent_models.py`, `api_models.py` — Typed Pydantic contracts.
6. `backend/app/llm/base.py`, `groq_provider.py`, `ollama_provider.py`, `provider_factory.py`, `token_pricing.py` — Switchable LLM backends.
7. `backend/app/mcp_servers/sql_guard.py` — AST SQL validator (`sqlglot`).
8. `backend/app/mcp_servers/ads_data_queries.py`, `anomaly_detector.py`, `ads_data_server.py` — Data MCP server and seasonality-aware anomaly detection.
9. `backend/app/memory/embedder.py`, `faiss_store.py`, `insight_writer.py`, `mcp_servers/memory_server.py` — FAISS vector memory.
10. `backend/app/mcp_servers/actions_server.py` & `backend/app/services/approval_service.py` — Bounded proposals and human approval.
11. `backend/app/mcp_servers/reporting_queries.py`, `reporting_server.py`, `services/report_service.py`, `weekly_report_scheduler.py` — Weekly reporting and cron job.
12. `backend/app/mcp_client/mcp_tool_loader.py` — How agents spawn MCP servers over stdio.
13. `backend/app/agents/run_limits.py`, `untrusted_data.py`, `agent_runner.py` — Shared LangGraph tool-calling loop.
14. `backend/app/agents/intent_classifier.py`, `analyst_agent.py`, `recommender_agent.py`, `reporter_agent.py`, `orchestrator.py` — Multi-agent routing.
15. `backend/app/main.py` & `backend/app/api/routes_*.py` — FastAPI HTTP/SSE endpoints.
16. `evals/dataset/questions.yaml`, `reference_answers.py`, `scorers.py`, `report_writer.py`, `run_evals.py` — 50-question evaluation harness.
17. `frontend/src/lib/api/client.ts` & `frontend/src/app/*/page.tsx` — Next.js UI.

---

## 3. End-to-end walkthrough of one request

**Question:** *"What was Client 1's CPA last week?"*

1. **UI submits request:** `frontend/src/app/chat/page.tsx` (`handleSubmit`) calls `streamChat(...)` in `frontend/src/lib/api/client.ts`, sending `POST /api/chat` with `{"question": "...", "client_id": 1}`.
2. **Route creates run record:** `backend/app/api/routes_chat.py` (`chat_stream`) calls `get_active_provider_config()` in `provider_factory.py` and `create_run_record()` in `run_recorder.py` to insert a `running` row in `agent_runs`, then returns an `EventSourceResponse`.
3. **SSE stream starts:** `_run_pipeline` in `routes_chat.py` emits `run_started` and calls `run_orchestrator()` in `backend/app/agents/orchestrator.py`.
4. **Intent classification:** `node_classify` calls `classify_intent()` (`backend/app/agents/intent_classifier.py`), which matches `"cpa"` in `_heuristic_intent` and returns `"data_question"`.
5. **Routing to Analyst:** `route_by_intent` sends execution to `node_analyst`, which calls `run_analyst()` (`backend/app/agents/analyst_agent.py`).
6. **Least-privilege MCP tool loading:** `run_analyst()` calls `load_tools_for_agent("analyst", servers=("ads_data", "memory"))` in `backend/app/mcp_client/mcp_tool_loader.py`, spawning `ads_data_server.py` and `memory_server.py` over stdio via `MultiServerMCPClient`.
7. **LangGraph tool-calling loop:** `run_tool_agent()` (`backend/app/agents/agent_runner.py`) initializes `RunTracker` (`run_limits.py`) and runs `model_node -> tool_node -> model_node`:
   - `model_node` checks `tracker.check_before_step()`, calls `bound_model.ainvoke(...)`, and calls `tracker.record_step(...)` using `extract_token_usage()`.
   - The LLM requests `compare_channels(client_id=1, start_date=..., end_date=...)`.
   - `tool_node` emits `tool_call` SSE event, invokes the MCP tool (which runs `compare_channels_data()` in `ads_data_queries.py` using `compute_derived_metrics()` from `db/metrics.py`), wraps the JSON output with `wrap_untrusted_tool_output()` (`untrusted_data.py`), and emits `tool_result`.
   - `model_node` receives the `<untrusted_tool_data>` `ToolMessage` and returns a JSON `AgentAnswer` with `key_figures`.
8. **Finalize & persist:** `parse_agent_answer()` (`agent_runner.py`) validates `AgentAnswer`, `estimate_cost_usd()` (`token_pricing.py`) computes cost, `node_finalize` (`orchestrator.py`) re-validates `AgentAnswer`, and `complete_run_record()` (`run_recorder.py`) saves steps, tokens, latency, and answer to `agent_runs`.
9. **Stream completes:** `routes_chat.py` emits `final_answer` and `run_finished`, and `ChatPage` + `AgentTracePanel` render the answer, `key_figures` badges, and tool trace.

---

## 4. Walkthrough of the approval flow

1. **Agent proposes bounded action:** When `intent == "recommendation"`, `run_recommender()` (`recommender_agent.py`) calls `propose_action()` in `backend/app/mcp_servers/actions_server.py`.
2. **Policy checks:** `propose_action_data()` calls `_validate_bounds_and_state()` to verify `evidence` is non-empty, `abs(change_pct) <= MAX_BUDGET_CHANGE_PCT` (30%), no duplicate `pending` action exists, and `_has_suspected_tracking_failure()` is `False` for scale-ups. It inserts `ProposedAction(status="pending")` and logs `"action_proposed"` in `ActionAuditLog`.
3. **Human reviews in UI:** `frontend/src/app/approvals/page.tsx` fetches `GET /api/actions?status=pending` (`routes_actions.py: get_actions`) and renders `ActionCard` (`action-card.tsx`).
4. **Human clicks Approve (or Reject):**
   - `approveAction()` in `client.ts` posts to `POST /api/actions/{id}/approve` (`routes_actions.py: post_approve_action`).
   - `approve_action()` (`backend/app/services/approval_service.py`) verifies `status == "pending"`, logs `"action_approved"`, calls `_apply_budget_mutation()` to update `Campaign.daily_budget` or `Campaign.status`, sets `status = "applied"`, and logs `"action_applied"` with `before`/`after` JSON snapshots.
5. **Memory writeback:** `approve_action()` calls `record_approved_action_insight()` (`backend/app/memory/insight_writer.py`)—or `record_rejected_action_insight()` with the reviewer's note on rejection—saving a new `Insight` row to Postgres and updating the `FaissStore` index (`faiss_store.py`).

---

## 5. Ten hands-on exercises

1. **Add a 5th ad channel:** Add `"tiktok"` to `CHANNEL_BASELINES` in `synthetic_catalog.py`, `VALID_CHANNELS` in `csv_import_service.py`, and `get_data_dictionary_data()` in `ads_data_queries.py`; verify with `pytest`.
2. **Add a new SQL attack test:** Add a tricky Postgres payload (e.g., CTE with `pg_stat_user_tables`) to `ATTACK_QUERIES` in `backend/tests/unit/test_sql_guard.py` and verify `sql_guard.py` blocks it.
3. **Add a new MCP tool:** Add `get_top_campaigns(client_id, limit)` to `ads_data_queries.py` and expose it with `@mcp.tool()` in `ads_data_server.py`; write a unit test in `test_ads_data_tools.py`.
4. **Tune the anomaly threshold:** Change `ANOMALY_ZSCORE_THRESHOLD` in `.env`, run `detect_anomalies` on Client 1 and Client 3, and verify S5 weekend dips remain unflagged.
5. **Prompt iteration + evals:** Edit `backend/app/agents/prompts/analyst.md` to refine how `key_figures` are named, then run `make eval PROVIDER=groq` and compare `docs/EVAL_RESULTS.md`.
6. **Inspect an MCP server standalone:** Run `npx @modelcontextprotocol/inspector python -m app.mcp_servers.ads_data_server` inside `backend/` and invoke `get_data_dictionary` interactively.
7. **Test CSV upload error handling:** Edit `docs/sample_upload.csv` to add one invalid row (`clicks > impressions`) and upload via `/settings` to inspect per-row errors.
8. **Rebuild FAISS from scratch:** Delete `./data/faiss/`, run `make rebuild-index`, and verify `memory_server.search_past_insights` still returns all insights from Postgres.
9. **Add a new eval question:** Append question `A16` to `evals/dataset/questions.yaml` with a `reference_sql` query and verify `test_eval_harness.py` validates it.
10. **Trace a live run in the DB:** Send a question in `/chat`, note the `run_id`, query `GET /api/runs/{run_id}`, and trace how `steps`, `prompt_tokens`, `est_cost_usd`, and `latency_ms` were recorded.
