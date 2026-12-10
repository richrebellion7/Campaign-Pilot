# backend/tests

Pytest unit and integration test suites with shared SQLite + `FakeChatModel` fixtures in `conftest.py`.
Runs offline without external API keys or Postgres via `pytest -m "not llm"`.
