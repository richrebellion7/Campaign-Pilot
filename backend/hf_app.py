"""
Hugging Face Spaces (Gradio SDK) entrypoint hosting the CampaignPilot FastAPI backend.

Role in the system : Bootstraps SQLite/FAISS demo state and serves FastAPI + Gradio on port 7860.
Read this after    : backend/app/main.py, backend/scripts/bootstrap_demo.py
Key functions      : build_hf_app, main
Design notes       : Named `hf_app.py` instead of `app.py` so Python's `app` package namespace
                     never collides with top-level imports (`from app.main import create_app`).
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "sqlite:///./data/campaignpilot.db")
os.environ.setdefault("READONLY_DATABASE_URL", "sqlite:///./data/campaignpilot.db")
os.environ.setdefault("FAISS_INDEX_DIR", "./data/faiss")
os.environ.setdefault("OUTBOX_DIR", "./outbox")

import gradio as gr  # noqa: E402
import uvicorn  # noqa: E402
from fastapi import FastAPI  # noqa: E402

from app.main import create_app  # noqa: E402
from scripts.bootstrap_demo import bootstrap  # noqa: E402


def _build_status_ui() -> gr.Blocks:
    with gr.Blocks(title="CampaignPilot API") as demo:
        gr.Markdown(
            "# CampaignPilot Backend API\n"
            "FastAPI + LangGraph + FastMCP + FAISS Vector Memory backend is live.\n\n"
            "- Interactive API Docs: [`/docs`](/docs)\n"
            "- Health Check: [`/api/health`](/api/health)\n"
        )
    return demo


def build_hf_app() -> FastAPI:
    """Initialize database/FAISS demo state and mount Gradio landing UI onto FastAPI."""
    bootstrap()
    fastapi_app = create_app()
    status_ui = _build_status_ui()
    mounted: FastAPI = gr.mount_gradio_app(fastapi_app, status_ui, path="/")
    return mounted


app = build_hf_app()


def main() -> None:
    """Run Uvicorn on the port expected by Hugging Face Spaces (default 7860)."""
    port = int(os.environ.get("PORT", "7860"))
    uvicorn.run(app, host="0.0.0.0", port=port)


if __name__ == "__main__":
    main()
