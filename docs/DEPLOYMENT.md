# Deployment, Staging & Operations Runbook

## 1. Reference Production Architecture

```text
                       HTTPS (TLS 1.3 + HSTS)
                                 |
                    +------------+------------+
                    |  Reverse Proxy / Edge   |
                    |  (Nginx / Caddy / ALB)  |
                    +-----+-------------+-----+
                          |             |
            / (Web UI)    |             |  /api/v1/* (API + Callbacks)
                          v             v
                 +--------+---+   +-----+--------+
                 | Next.js 15 |   | FastAPI API  | <-- DATABASE_URL (dukapilot_app, NOBYPASSRLS)
                 | Frontend   |   | (uvicorn)    | <-- SYSTEM_DATABASE_URL (dukapilot_system, admin only)
                 +------------+   +------+-------+
                                         |
                      +------------------+------------------+
                      |                                     |
                      v                                     v
           +----------+----------+               +----------+----------+
           |  PostgreSQL 16      |               |  Redis 7            |
           |  FORCE RLS (28 tbl) |               |  Celery Broker      |
           +----------+----------+               +----------+----------+
                      ^                                     ^
                      |                                     |
           +----------+----------+                          |
           | Celery Worker/Beat  |--------------------------+
           | Outbox, Alerts, SMS |  (SYSTEM_DATABASE_URL -> sets per-tenant context)
           +---------------------+
```

## 2. Local Development

Run directly with SQLite (zero setup) or with PostgreSQL 16 + Redis via Docker Compose:

```bash
cp .env.example .env
docker compose up --build -d
```

## 3. Staging Environment (Pre-Launch External Verification)

Before promoting any release to production, run a dedicated staging environment mirroring production topology with external sandbox credentials:

1. **Safaricom Daraja Sandbox**: Configure `MPESA_ENV=sandbox`, sandbox `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY`, `MPESA_INITIATOR_NAME`, `MPESA_SECURITY_CREDENTIAL`, a public HTTPS `MPESA_RESULT_URL=https://staging-api.example.com/api/v1/mpesa/daraja/callback?token=<MPESA_CALLBACK_TOKEN>`, and `MPESA_STK_CALLBACK_URL`.
2. **Email & SMS Sandbox**: Configure staging SMTP credentials and Africa's Talking `sandbox` (`AFRICASTALKING_USERNAME=sandbox`) to verify real outbox dispatch, retry, and dead-letter visibility.
3. **Monitoring & Error Reporting**: Collect structured JSON API/worker logs centrally, alert on HTTP 5xx spikes, dead-lettered `OutboxEvent` rows, `SecurityEvent` spikes (`mpesa_amount_mismatch`, `billing_payment_amount_mismatch`), and failed backup jobs.

## 4. Production Rollout Checklist

1. Configure strong random secrets in your secrets manager before setting `ENVIRONMENT=production`:
   - `SECRET_KEY` (32+ bytes), `MPESA_CALLBACK_TOKEN` (32+ bytes), `MPESA_WEBHOOK_SECRET` (24+ bytes), `BILLING_WEBHOOK_SECRET` (24+ bytes)
   - `COOKIE_SECURE=true`, `SEED_DEMO_ON_STARTUP=false`
   - Application startup fails fast in production if default secrets or insecure cookies are detected.
2. Provision three separated PostgreSQL roles (`infrastructure/postgres/init-roles.sql`):
   - **Schema owner (`MIGRATION_DATABASE_URL`, `dukapilot`)**: used ONLY for Alembic migrations.
   - **Runtime app role (`DATABASE_URL`, `dukapilot_app`)**: `NOSUPERUSER NOBYPASSRLS` so PostgreSQL `FORCE ROW LEVEL SECURITY` fail-closed policies can never be bypassed at runtime (even if a session sets custom GUCs).
   - **System worker/admin role (`SYSTEM_DATABASE_URL`, `dukapilot_system`)**: `NOSUPERUSER BYPASSRLS`, restricted strictly to outbox/Celery workers and platform admin summaries.
   - *Managed PostgreSQL Note (RDS / Cloud SQL)*: Ensure the two narrow `SECURITY DEFINER` lookup functions installed in `0004_rls_security_definer` are owned by a role with `BYPASSRLS` (`dukapilot_system` or the RDS master role) so `dukapilot_app` can invoke them safely without broad table access.
3. **Always take a verified backup BEFORE running migrations:**
   ```bash
   ./infrastructure/backup/backup.sh
   cd backend && DATABASE_URL="$MIGRATION_DATABASE_URL" alembic upgrade head
   ```
4. Verify liveness & readiness probes:
   - `GET /health/live` -> `{"status":"alive"}`
   - `GET /health/ready` -> `{"status":"ready"}` (verifies database connectivity)
5. Run separate API (`uvicorn`) and Worker (`celery -A app.workers.celery_app worker --beat`) containers.

## 5. Backup & Tested Restore Procedure

Backups are only valid when restores are tested regularly:

```bash
# 1. Create compressed PostgreSQL custom-format backup + SHA-256 checksum
./infrastructure/backup/backup.sh

# 2. Restore into an isolated temporary verification database & validate row counts + ledger balance
./infrastructure/backup/restore_verify.sh backups/<latest>.dump
```

Run `restore_verify.sh` weekly on staging and record restore duration (RTO) and transaction completeness (RPO) in the operational log.

## 6. Safe Rollback Procedure

1. Capture a fresh pre-rollback database snapshot (`./infrastructure/backup/backup.sh`).
2. Roll back API and frontend container images to the previous release tag.
3. For reversible incremental migrations (such as `0004_rls_security_definer` or `0003_payment_hardening`), downgrade only the target step:
   ```bash
   cd backend && DATABASE_URL="$MIGRATION_DATABASE_URL" alembic downgrade -1
   ```
   Never run `alembic downgrade base` on a production database containing customer records.
