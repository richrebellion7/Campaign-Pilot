"""
Integration tests covering all FastAPI endpoints, SSE streaming, auth, and error format.

Role in the system : Verifies M8 acceptance criteria across all `/api/*` routes.
Read this after    : backend/app/main.py, backend/app/api/routes_chat.py
Key functions      : test_campaigns_actions_reports_settings_and_upload_endpoints,
                     test_chat_sse_stream_persists_agent_run_and_emits_events,
                     test_api_key_and_payload_limits_return_standard_errors
Design notes       : Uses FastAPI TestClient wired to seeded in-memory SQLite and FakeChatModel.
"""

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings
from app.llm.provider_factory import reset_active_provider_override
from app.main import create_app
from app.mcp_servers.actions_server import propose_action_data
from app.memory.embedder import HashingEmbedder
from app.memory.faiss_store import FaissStore
from tests.conftest import FakeChatModel


def test_campaigns_actions_reports_settings_and_upload_endpoints(
    seeded_session: tuple[Session, dict[str, Any]],
    tmp_path: Path,
) -> None:
    """Verify REST endpoints for campaigns, actions, reports, upload, settings, and errors."""
    session, gt = seeded_session
    factory = sessionmaker(
        bind=session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False
    )
    app = create_app(
        session_factory=factory,
        start_scheduler=False,
        settings=Settings(outbox_dir=tmp_path / "outbox", faiss_index_dir=tmp_path / "faiss"),
    )
    test_store = FaissStore(index_dir=tmp_path / "faiss", embedder=HashingEmbedder(dim=128))
    test_store.rebuild_from_db(session)
    app.state.faiss_store_override = test_store
    client = TestClient(app)

    # Clients & campaigns
    clients_resp = client.get("/api/clients")
    assert clients_resp.status_code == 200
    assert len(clients_resp.json()) == 3

    camps_resp = client.get("/api/campaigns?client_id=1")
    assert camps_resp.status_code == 200
    assert len(camps_resp.json()) == 8

    metrics_resp = client.get(f"/api/campaigns/{gt['scenarios']['S3']['campaign_id']}/metrics")
    assert metrics_resp.status_code == 200
    assert len(metrics_resp.json()) > 0

    # Standard 404 error envelope
    missing_resp = client.get("/api/campaigns/9999/metrics")
    assert missing_resp.status_code == 404
    assert "error" in missing_resp.json()
    assert missing_resp.json()["error"]["code"] == "http_404"

    # Actions list + approve
    prop = propose_action_data(
        session,
        campaign_id=gt["scenarios"]["S3"]["campaign_id"],
        action_type="increase_budget",
        change_pct=15.0,
        rationale="Strong ROAS winner.",
        evidence=[{"metric": "roas", "value": 8.0, "period": "last_30d"}],
    )
    session.commit()

    actions_resp = client.get("/api/actions?status=pending")
    assert actions_resp.status_code == 200
    assert any(a["id"] == prop.action_id for a in actions_resp.json())

    approve_resp = client.post(f"/api/actions/{prop.action_id}/approve", json={"note": "LGTM"})
    assert approve_resp.status_code == 200
    assert approve_resp.json()["status"] == "applied"

    # Reports generate + list + detail
    gen_resp = client.post(
        "/api/reports/generate", json={"client_id": 1, "week_start": "2026-12-04"}
    )
    assert gen_resp.status_code == 200
    report_id = gen_resp.json()["results"][0]["report_id"]

    reports_resp = client.get("/api/reports?client_id=1")
    assert reports_resp.status_code == 200
    assert len(reports_resp.json()) >= 1

    detail_resp = client.get(f"/api/reports/{report_id}")
    assert detail_resp.status_code == 200
    assert "Weekly Performance Report" in detail_resp.json()["markdown_body"]

    # CSV upload
    csv_bytes = (
        b"date,campaign_name,channel,impressions,clicks,spend,conversions,revenue\n"
        b"2026-12-18,Uploaded Test Camp,meta_ads,5000,100,120.00,5,500.00\n"
    )
    upload_resp = client.post(
        "/api/data/upload",
        data={"client_id": "1"},
        files={"file": ("metrics.csv", csv_bytes, "text/csv")},
    )
    assert upload_resp.status_code == 200
    assert upload_resp.json()["rows_upserted"] == 1

    # Settings get + switch provider
    try:
        settings_resp = client.get("/api/settings")
        assert settings_resp.status_code == 200
        switch_resp = client.put(
            "/api/settings/llm-provider",
            json={"provider": "ollama", "model": "llama3.1:8b"},
        )
        assert switch_resp.status_code == 200
        assert switch_resp.json()["llm_provider"] == "ollama"
    finally:
        reset_active_provider_override()


def test_chat_sse_stream_persists_agent_run_and_emits_events(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify POST /api/chat streams SSE events and saves the trace for GET /api/runs/{id}."""
    session, _ = seeded_session
    factory = sessionmaker(
        bind=session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False
    )
    app = create_app(session_factory=factory, start_scheduler=False)

    @tool
    def list_clients() -> list[dict[str, Any]]:
        """List clients."""
        return [{"id": 1, "name": "Glow Botanics"}]

    app.state.chat_model_override = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"id": "c1", "name": "list_clients", "args": {}}],
                usage_metadata={"input_tokens": 50, "output_tokens": 15, "total_tokens": 65},
            ),
            AIMessage(
                content=json.dumps(
                    {
                        "answer_text": "Found Glow Botanics (client 1).",
                        "key_figures": {"client_count": 1.0},
                        "referenced_campaign_ids": [],
                        "caveats": [],
                        "proposed_action_ids": [],
                    }
                ),
                usage_metadata={"input_tokens": 80, "output_tokens": 25, "total_tokens": 105},
            ),
        ]
    )
    app.state.tools_by_role_override = {"analyst": [list_clients]}

    client = TestClient(app)
    resp = client.post(
        "/api/chat", json={"question": "List clients spend overview", "client_id": 1}
    )
    assert resp.status_code == 200
    body = resp.text
    for expected_event in (
        "event: run_started",
        "event: tool_call",
        "event: tool_result",
        "event: final_answer",
        "event: run_finished",
    ):
        assert expected_event in body

    runs_resp = client.get("/api/runs")
    assert runs_resp.status_code == 200
    run_id = runs_resp.json()[0]["id"]

    run_detail = client.get(f"/api/runs/{run_id}")
    assert run_detail.status_code == 200
    data = run_detail.json()
    assert data["status"] == "completed"
    assert data["prompt_tokens"] == 130
    assert data["completion_tokens"] == 40
    assert len(data["steps"]) == 1


def test_api_key_and_payload_limits_return_standard_errors(
    seeded_session: tuple[Session, dict[str, Any]],
) -> None:
    """Verify optional X-API-Key guard and request size limits work with standard errors."""
    session, _ = seeded_session
    factory = sessionmaker(
        bind=session.get_bind(), autoflush=False, autocommit=False, expire_on_commit=False
    )
    app = create_app(
        session_factory=factory,
        start_scheduler=False,
        settings=Settings(api_key="secret-token", max_request_bytes=1024),
    )
    client = TestClient(app)

    # Health remains accessible without API key.
    assert client.get("/api/health").status_code == 200

    # Protected route rejects missing/bad key.
    unauth = client.get("/api/clients")
    assert unauth.status_code == 401
    assert unauth.json()["error"]["code"] == "unauthorized"

    # Protected route succeeds with valid key.
    authed = client.get("/api/clients", headers={"X-API-Key": "secret-token"})
    assert authed.status_code == 200

    # Oversized body triggers 413.
    big_resp = client.post(
        "/api/chat",
        headers={"X-API-Key": "secret-token"},
        json={"question": "x" * 1500},
    )
    assert big_resp.status_code == 413
    assert big_resp.json()["error"]["code"] == "payload_too_large"
