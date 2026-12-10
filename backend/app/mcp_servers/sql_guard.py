"""
AST-based SQL guard enforcing strict read-only, view-only SELECT queries.

Role in the system : First defense layer in `ads_data_server.run_readonly_sql` before hitting
                     the PostgreSQL `readonly_agent` database role.
Read this after    : backend/app/db/views.sql, backend/app/db/readonly_role.sql
Key functions      : SQLGuardError, validate_and_rewrite_sql
Design notes       : Uses sqlglot AST parsing rather than fragile regexes so nested CTEs,
                     UNIONs, subqueries, and function smuggling are inspected structurally.
                     Rejects comments (`--`, `/* */`) and multi-statement `;` smuggling.
"""

from typing import Literal

import sqlglot
from sqlglot import TokenType, exp
from sqlglot.errors import ParseError

from app.config import get_settings

ALLOWED_VIEWS: frozenset[str] = frozenset({"v_campaigns", "v_daily_metrics"})
ALLOWED_SCHEMAS: frozenset[str] = frozenset({"", "public"})

# Functions blocked for security (file I/O, sleep/DoS, system metadata, extensions).
BLOCKED_FUNCTIONS: frozenset[str] = frozenset(
    {
        "pg_sleep",
        "pg_read_file",
        "pg_read_binary_file",
        "pg_ls_dir",
        "pg_stat_file",
        "pg_terminate_backend",
        "pg_cancel_backend",
        "lo_import",
        "lo_export",
        "lo_get",
        "lo_put",
        "dblink",
        "dblink_exec",
        "dblink_connect",
        "query_to_xml",
        "cursor_to_xml",
        "inet_server_addr",
        "inet_client_addr",
        "current_setting",
        "set_config",
        "version",
        "current_version",
        "current_user",
        "session_user",
        "user",
        "sqlite_version",
        "load_extension",
        "randomblob",
    }
)

DISALLOWED_AST_NODES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Create,
    exp.Alter,
    exp.Merge,
    exp.Command,
    exp.Copy,
    exp.Set,
    exp.Transaction,
    exp.Commit,
    exp.Rollback,
    exp.Use,
    exp.Grant,
    exp.Revoke,
    exp.Into,
    exp.Lock,
)


class SQLGuardError(ValueError):
    """Raised when an agent-submitted SQL query violates read-only policy."""


def _check_tokens_for_smuggling(query: str) -> None:
    """Reject SQL comments and non-trailing semicolons via sqlglot's lexer."""
    try:
        tokens = sqlglot.tokenize(query, read="postgres")
    except Exception as exc:
        raise SQLGuardError(f"Failed to tokenize SQL query: {exc}") from exc

    if not tokens:
        raise SQLGuardError("Query is empty.")

    for idx, tok in enumerate(tokens):
        if tok.comments:
            raise SQLGuardError("SQL comments (-- or /* */) are not allowed.")
        if tok.token_type == TokenType.SEMICOLON and idx != len(tokens) - 1:
            raise SQLGuardError("Multiple SQL statements or embedded semicolons are not allowed.")


def _validate_statement_structure(stmt: exp.Expr) -> None:
    """Ensure the top-level AST is a SELECT (or UNION of SELECTs) with no write nodes."""
    if not isinstance(stmt, (exp.Select, exp.Union)):
        raise SQLGuardError(f"Only SELECT statements are allowed; got {type(stmt).__name__}.")

    for node in stmt.walk():
        if isinstance(node, DISALLOWED_AST_NODES):
            raise SQLGuardError(f"Disallowed SQL operation inside query: {type(node).__name__}.")

    if isinstance(stmt, exp.Union):
        for branch in (stmt.left, stmt.right):
            if branch is not None and not isinstance(branch, (exp.Select, exp.Union)):
                raise SQLGuardError("UNION branches must be SELECT statements.")


def _validate_tables_and_functions(stmt: exp.Expr) -> None:
    """Ensure only allow-listed views are referenced and dangerous functions are blocked."""
    cte_names = {cte.alias_or_name.lower() for cte in stmt.find_all(exp.CTE) if cte.alias_or_name}

    for table in stmt.find_all(exp.Table):
        schema_name = (table.db or "").lower()
        table_name = (table.name or "").lower()
        catalog_name = (table.catalog or "").lower()

        if catalog_name:
            raise SQLGuardError(f"Cross-database reference '{catalog_name}' is not allowed.")
        if schema_name not in ALLOWED_SCHEMAS:
            raise SQLGuardError(
                f"Schema '{schema_name}' is not allowed. Only public views may be queried."
            )
        if table_name in cte_names and not schema_name:
            continue
        if table_name.startswith(("pg_", "sql_")) or table_name not in ALLOWED_VIEWS:
            allowed = ", ".join(sorted(ALLOWED_VIEWS))
            raise SQLGuardError(
                f"Table or view '{table_name}' is not permitted. Allowed views: {allowed}."
            )

    for func in stmt.find_all(exp.Func):
        func_name = func.sql_name().lower()
        if func_name.startswith("pg_") or func_name in BLOCKED_FUNCTIONS:
            raise SQLGuardError(f"Function '{func_name}' is blocked by SQL guard policy.")

    for anon in stmt.find_all(exp.Anonymous):
        anon_name = anon.name.lower()
        if anon_name.startswith("pg_") or anon_name in BLOCKED_FUNCTIONS:
            raise SQLGuardError(f"Function '{anon_name}' is blocked by SQL guard policy.")


def _enforce_row_limit(stmt: exp.Expr, max_rows: int) -> exp.Expr:
    """Attach or clamp a LIMIT clause so queries never return unbounded rows."""
    limit_node = stmt.args.get("limit")
    if isinstance(stmt, (exp.Select, exp.Union)):
        if limit_node is not None:
            expr = limit_node.expression
            if isinstance(expr, exp.Literal) and expr.is_int:
                requested = int(expr.this)
                if 1 <= requested <= max_rows:
                    return stmt
        return stmt.limit(max_rows)
    return stmt


def validate_and_rewrite_sql(query: str, max_rows: int | None = None) -> str:
    """Validate an agent-written SQL query and return a safe LIMIT-bounded SQL string.

    Args:
        query: Raw SQL string proposed by an agent.
        max_rows: Optional row limit override; defaults to `Settings.sql_row_limit`.

    Returns:
        Normalized PostgreSQL SELECT query with enforced `LIMIT <= max_rows`.

    Raises:
        SQLGuardError: If parsing fails or any safety policy check is violated.

    Why: Parsing into a sqlglot AST catches obfuscation (CTEs, subqueries, UNIONs,
    system tables) that string/regex blacklists routinely miss.
    """
    raw = query.strip()
    if not raw:
        raise SQLGuardError("Query cannot be empty.")

    _check_tokens_for_smuggling(raw)

    try:
        parsed = sqlglot.parse(raw, read="postgres")
    except ParseError as exc:
        raise SQLGuardError(f"Invalid SQL syntax: {exc}") from exc

    statements = [s for s in parsed if s is not None]
    if len(statements) != 1:
        raise SQLGuardError("Exactly one SQL SELECT statement is required.")

    stmt = statements[0]
    _validate_statement_structure(stmt)
    _validate_tables_and_functions(stmt)

    limit_cap = max_rows if max_rows is not None else get_settings().sql_row_limit
    bounded = _enforce_row_limit(stmt, limit_cap)
    return bounded.sql(dialect="postgres")


SqlDialect = Literal["postgres"]
