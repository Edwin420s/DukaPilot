-- Dedicated non-superuser application role that CANNOT bypass PostgreSQL Row-Level Security (RLS).
-- Schema migrations run as the database owner (dukapilot); runtime API and Celery workers connect as dukapilot_app.

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dukapilot_app') THEN
        CREATE ROLE dukapilot_app LOGIN PASSWORD 'dukapilot_app_change_in_prod'
            NOSUPERUSER NOCREATEDB NOCREATEROLE NOINHERIT NOBYPASSRLS;
    END IF;
END
$$;

GRANT CONNECT ON DATABASE dukapilot TO dukapilot_app;
GRANT USAGE ON SCHEMA public TO dukapilot_app;

-- Grant DML on all existing and future tables/sequences created by the migration owner role
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO dukapilot_app;
GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO dukapilot_app;

ALTER DEFAULT PRIVILEGES FOR ROLE dukapilot IN SCHEMA public
    GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO dukapilot_app;

ALTER DEFAULT PRIVILEGES FOR ROLE dukapilot IN SCHEMA public
    GRANT USAGE, SELECT ON SEQUENCES TO dukapilot_app;
