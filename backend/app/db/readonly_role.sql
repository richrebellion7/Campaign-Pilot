-- Least-privilege PostgreSQL role used exclusively by run_readonly_sql.
-- Grants SELECT only on v_campaigns and v_daily_metrics; revokes base table access.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'readonly_agent') THEN
        CREATE ROLE readonly_agent WITH LOGIN PASSWORD 'readonly_agent';
    END IF;
END
$$;

REVOKE ALL ON SCHEMA public FROM readonly_agent;
GRANT USAGE ON SCHEMA public TO readonly_agent;

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM readonly_agent;
GRANT SELECT ON v_campaigns TO readonly_agent;
GRANT SELECT ON v_daily_metrics TO readonly_agent;
