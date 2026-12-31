-- Separated least-privilege PostgreSQL roles for DukaPilot:
-- 1. dukapilot (schema owner): used ONLY for running Alembic DDL migrations (MIGRATION_DATABASE_URL).
-- 2. dukapilot_app (NOSUPERUSER NOBYPASSRLS): used for ALL tenant-facing API requests (DATABASE_URL).
--    Cannot bypass RLS under any circumstance — no session GUC escape hatch exists in RLS policies.
-- 3. dukapilot_system (NOSUPERUSER BYPASSRLS): used ONLY by the dedicated privileged engine (SYSTEM_DATABASE_URL)
--    for platform admin aggregates, demo seeding, and Celery outbox/insights workers.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dukapilot_app') THEN
        CREATE ROLE dukapilot_app LOGIN PASSWORD 'dukapilot_app_change_in_prod'
            NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;

    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dukapilot_system') THEN
        CREATE ROLE dukapilot_system LOGIN PASSWORD 'dukapilot_sys_change_in_prod'
            NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT BYPASSRLS;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE dukapilot TO dukapilot_app, dukapilot_system;
GRANT USAGE ON SCHEMA public TO dukapilot_app, dukapilot_system;

GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO dukapilot_app, dukapilot_system;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO dukapilot_app, dukapilot_system;

ALTER DEFAULT PRIVILEGES FOR ROLE dukapilot IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO dukapilot_app, dukapilot_system;

ALTER DEFAULT PRIVILEGES FOR ROLE dukapilot IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO dukapilot_app, dukapilot_system;
