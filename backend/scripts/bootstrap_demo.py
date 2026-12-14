"""
Idempotent startup bootstrap script for containerized CampaignPilot deployments.

Role in the system : Runs Alembic migrations, seeds initial demo data if empty, and builds FAISS.
Read this after    : backend/scripts/generate_synthetic_data.py
Key functions      : bootstrap, main
Design notes       : Safe to execute on every container restart because existing clients and
                     existing FAISS index files are left untouched.
"""

from __future__ import annotations

import sys
from pathlib import Path

_BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import func, select  # noqa: E402

from app.config import get_settings  # noqa: E402
from app.db.models import Client  # noqa: E402
from app.db.session import session_scope  # noqa: E402
from app.memory.faiss_store import FaissStore  # noqa: E402
from scripts.generate_synthetic_data import seed_database  # noqa: E402


def _run_migrations() -> None:
    cfg = Config(str(_BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(_BACKEND_DIR / "migrations"))
    command.upgrade(cfg, "head")


def bootstrap() -> None:
    """Ensure DB schema, initial demo data, and FAISS vector index are ready."""
    _run_migrations()
    settings = get_settings()
    with session_scope() as session:
        client_count = session.scalar(select(func.count(Client.id))) or 0
        if client_count == 0:
            seed_database(session)
            session.commit()

        store = FaissStore(index_dir=settings.faiss_index_dir)
        if not store.load():
            store.rebuild_from_db(session)


def main() -> None:
    """CLI entrypoint run before starting uvicorn in container deployments."""
    bootstrap()


if __name__ == "__main__":
    main()
