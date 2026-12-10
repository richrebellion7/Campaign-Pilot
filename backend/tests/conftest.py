"""
Shared pytest fixtures for unit and integration test suites.

Role in the system : Provides isolated in-memory database sessions and deterministic fake LLMs.
Read this after    : backend/pyproject.toml
Key functions      : N/A (extended across M1-M6)
Design notes       : Uses in-memory SQLite for fast unit/integration tests when Postgres is not
                     running locally, while keeping Postgres dialect SQL in views/migrations.
"""
