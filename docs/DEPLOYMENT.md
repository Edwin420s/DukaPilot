# Deployment & Operations Runbook

## 1. Local Development
Run directly with SQLite (zero setup) or with PostgreSQL 16 + Redis via Docker Compose:
```bash
docker compose up --build -d
```

## 2. Production Rollout Checklist
1. Configure strong random secrets in your secrets manager before setting `ENVIRONMENT=production`:
   - `SECRET_KEY` (32+ bytes), `MPESA_WEBHOOK_SECRET` (24+ bytes), `BILLING_WEBHOOK_SECRET` (24+ bytes)
   - `COOKIE_SECURE=true`, `SEED_DEMO_ON_STARTUP=false`
   - Note: application startup fails fast in production if default secrets or insecure cookies are detected.
2. Provision separated PostgreSQL roles (see `infrastructure/postgres/init-roles.sql`):
   - **Schema owner (`MIGRATION_DATABASE_URL`)**: used only when running `alembic upgrade head`.
   - **Runtime app role (`DATABASE_URL`, e.g. `dukapilot_app`)**: `NOSUPERUSER NOBYPASSRLS` so PostgreSQL `FORCE ROW LEVEL SECURITY` fail-closed tenant policies can never be bypassed at runtime.
3. Configure external provider integrations as needed:
   - Safaricom Daraja (`MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY`, `MPESA_INITIATOR_NAME`, `MPESA_SECURITY_CREDENTIAL`, `MPESA_RESULT_URL`, `MPESA_STK_CALLBACK_URL`)
   - Outbound Email (`SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM_EMAIL`)
   - Outbound Kenya SMS (`SMS_API_KEY`, `AFRICASTALKING_USERNAME`, `AFRICASTALKING_SENDER_ID`)
4. **Always take a verified backup BEFORE running migrations:**
   ```bash
   ./infrastructure/backup/backup.sh
   cd backend && DATABASE_URL="$MIGRATION_DATABASE_URL" alembic upgrade head
   ```
5. Verify liveness & readiness probes:
   - `GET /health/live` -> `{"status":"alive"}`
   - `GET /health/ready` -> `{"status":"ready"}` (verifies database connectivity)
6. Run separate API (`uvicorn`) and Worker (`celery -A app.workers.celery_app worker --beat`) containers.
7. Schedule automated backups (`infrastructure/backup/backup.sh`) and periodic restore drills (`infrastructure/backup/restore_verify.sh`).

## 3. Safe Rollback Procedure
1. Capture a fresh pre-rollback database snapshot (`./infrastructure/backup/backup.sh`).
2. Roll back API and frontend container images to the previous release tag.
3. For reversible incremental migrations (such as `0003_billing_mpesa_outbox_hardening`), downgrade only the target step:
   ```bash
   cd backend && DATABASE_URL="$MIGRATION_DATABASE_URL" alembic downgrade -1
   ```
   Never run `alembic downgrade base` on a production database containing customer records.
