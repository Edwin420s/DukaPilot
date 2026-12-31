# Deployment, Staging & Operations Runbook

## 1. Reference Production Architecture (Structurally Separated Privileges)

```text
                       HTTPS (TLS 1.3 + HSTS)
                                 |
                    +------------+------------+
                    |  Reverse Proxy / Edge   |  <-- Scrub query strings on /api/v1/mpesa/daraja/callback
                    |  (Nginx / Caddy / ALB)  |
                    +-----+-------------+-----+
                          |             |
            / (Web UI)    |             |  /api/v1/* (API + Callbacks)
                          v             v
                 +--------+---+   +-----+--------+
                 | Next.js 15 |   | FastAPI API  |  PROCESS_ROLE=api
                 | Frontend   |   | (uvicorn)    |  DATABASE_URL ONLY (dukapilot_app, NOBYPASSRLS)
                 +------------+   +------+-------+  (ZERO SYSTEM_DATABASE_URL / owner credentials!)
                                         |
                      +------------------+------------------+
                      |                                     |
                      v                                     v
           +----------+----------+               +----------+----------+
           |  PostgreSQL 16      |               |  Redis 7            |
           |  FORCE RLS (28 tbl) |               |  Celery Broker      |
           +----------+----------+               +----------+----------+
               ^               ^                            ^
               |               |                            |
     +---------+------+   +----+----------------+           |
     | One-Shot       |   | Celery Worker/Beat  |-----------+
     | migrate job    |   | PROCESS_ROLE=worker |  SYSTEM_DATABASE_URL (dukapilot_system, BYPASSRLS)
     | (dukapilot)    |   | Outbox, Alerts, SMS |  (Isolated container, no public HTTP listener)
     +----------------+   +---------------------+
```

## 2. Local Development vs. Production Compose

- **Local Development (`docker-compose.yml`)**: Includes convenient local defaults and runs `migrate` -> `backend` (`dukapilot_app` only) + `worker` (`dukapilot_system`) + `frontend`.
  ```bash
  cp .env.example .env
  docker compose up --build -d
  ```
- **Staging / Production (`docker-compose.prod.yml`)**: Contains **zero fallback passwords or dev secrets** — Docker Compose and FastAPI startup validation both fail fast if any secret, role password, HTTPS callback URL, or privilege boundary is misconfigured.
  ```bash
  docker compose -f docker-compose.prod.yml up --build -d
  ```

## 3. Staging Environment (Pre-Launch External Verification)

Before promoting any release to production, run a dedicated staging environment mirroring production topology with external sandbox credentials:

1. **Safaricom Daraja Sandbox**: Configure `MPESA_ENV=sandbox`, sandbox `MPESA_CONSUMER_KEY`, `MPESA_CONSUMER_SECRET`, `MPESA_SHORTCODE`, `MPESA_PASSKEY`, `MPESA_INITIATOR_NAME`, `MPESA_SECURITY_CREDENTIAL`, a public HTTPS `MPESA_RESULT_URL`, and HTTPS `MPESA_STK_CALLBACK_URL`.
2. **Callback Secret Hygiene**: Prefer injecting `Authorization: Bearer <MPESA_CALLBACK_TOKEN>` or `X-Callback-Token` at your edge/relay when possible; if Safaricom posts directly to `?token=<MPESA_CALLBACK_TOKEN>`, configure your reverse proxy (Nginx/Caddy/ALB) to omit `$args` / query strings from access logs on `/api/v1/mpesa/daraja/callback` and restrict `MPESA_ALLOWED_CALLBACK_IPS` to Safaricom's egress CIDRs.
3. **Email & SMS Sandbox**: Configure staging SMTP credentials and Africa's Talking `sandbox` (`AFRICASTALKING_USERNAME=sandbox`) to verify real outbox dispatch, retry, and dead-letter visibility.
4. **Monitoring & Error Reporting**: Collect structured JSON API/worker logs centrally, alert on HTTP 5xx spikes, dead-lettered `OutboxEvent` rows, `SecurityEvent` spikes (`mpesa_callback_mismatch`, `billing_payment_amount_mismatch`), and failed backup jobs.

## 4. Production Rollout Checklist

1. Configure strong unique secrets in your secrets manager before setting `ENVIRONMENT=production`:
   - `SECRET_KEY` (32+ bytes), `MPESA_CALLBACK_TOKEN` (24+ bytes), `MPESA_WEBHOOK_SECRET` (24+ bytes), `BILLING_WEBHOOK_SECRET` (24+ bytes)
   - Unique passwords for `POSTGRES_OWNER_PASSWORD`, `POSTGRES_APP_PASSWORD`, and `POSTGRES_SYS_PASSWORD`
   - `COOKIE_SECURE=true`, `SEED_DEMO_ON_STARTUP=false`
   - Application startup (`validate_production_settings`) fails fast if `PROCESS_ROLE=api` receives `SYSTEM_DATABASE_URL`, if `DATABASE_URL` connects as `dukapilot` / `dukapilot_system`, if placeholder passwords are present, or if active Daraja callbacks lack HTTPS or a strong `MPESA_CALLBACK_TOKEN`.
2. Provision three separated PostgreSQL roles (`infrastructure/postgres/init-roles.sql`):
   - **Schema owner (`dukapilot`)**: used ONLY by the one-shot `migrate` job (`PROCESS_ROLE=migration`).
   - **Runtime app role (`dukapilot_app`)**: `NOSUPERUSER NOBYPASSRLS`, used exclusively by the HTTP API (`PROCESS_ROLE=api`).
   - **System worker role (`dukapilot_system`)**: `NOSUPERUSER BYPASSRLS`, used exclusively by the isolated Celery worker (`PROCESS_ROLE=worker`).
   - *Managed PostgreSQL Note (RDS / Cloud SQL)*: Ensure the narrow `SECURITY DEFINER` lookup/metrics functions installed in `0004_rls_security_definer` and `0005_isolate_privileged_db` are owned by a role with `BYPASSRLS` (`dukapilot_system` or the RDS master role) so `dukapilot_app` can execute them without broad table access.
3. **Always take a verified backup BEFORE running migrations:**
   ```bash
   ./infrastructure/backup/backup.sh
   cd backend && PROCESS_ROLE=migration DATABASE_URL="$MIGRATION_DATABASE_URL" alembic upgrade head
   ```
4. Verify liveness & readiness probes:
   - `GET /health/live` -> `{"status":"alive"}`
   - `GET /health/ready` -> `{"status":"ready"}` (verifies database connectivity)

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
2. Roll back API, worker, and frontend container images to the previous release tag.
3. For reversible incremental migrations (such as `0005_isolate_privileged_db`, `0004_rls_security_definer`, or `0003_payment_hardening`), downgrade only the target step:
   ```bash
   cd backend && PROCESS_ROLE=migration DATABASE_URL="$MIGRATION_DATABASE_URL" alembic downgrade -1
   ```
   Never run `alembic downgrade base` on a production database containing customer records.
