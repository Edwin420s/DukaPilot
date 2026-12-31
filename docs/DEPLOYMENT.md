# Deployment & Operations Runbook

## 1. Local Development
Run directly with SQLite (zero setup) or with PostgreSQL + Redis via Docker Compose:
```bash
docker compose up --build -d
```

## 2. Production Rollout Checklist
1. Configure a strong random `SECRET_KEY` (32+ bytes), `ENVIRONMENT=production`, `COOKIE_SECURE=true`, and `SEED_DEMO_ON_STARTUP=false` in your secrets manager.
2. Point `DATABASE_URL` to managed PostgreSQL with TLS enabled and `REDIS_URL` to authenticated Redis.
3. Run migrations before starting new application instances:
   ```bash
   cd dukapilot/backend && alembic upgrade head
   ```
4. Verify liveness & readiness probes:
   - `GET /health/live` → `{"status":"alive"}`
   - `GET /health/ready` → `{"status":"ready"}` (verifies database connectivity)
5. Run separate API (`uvicorn`) and Worker (`celery -A app.workers.celery_app worker --beat`) containers.
6. Schedule encrypted backups via `infrastructure/backup/backup.sh` and perform periodic restore drills using `infrastructure/backup/restore_verify.sh`.

## 3. Rollback Procedure
1. Roll back application containers to the previous release image.
2. If a schema rollback is required, execute `alembic downgrade -1` after taking a fresh database snapshot.
