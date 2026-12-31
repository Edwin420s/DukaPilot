# System Architecture

DukaPilot is built as a **modular monolith with background worker support** designed for strong transactional accounting consistency, straightforward deployment, and clear domain boundaries.

## Components

- **Web & Mobile PWA (`frontend/`)**: Responsive Next.js React application with Tailwind CSS, Recharts visualizations, English & Kiswahili localization, Service Worker shell caching, and IndexedDB local drafts / pending-sync queue.
- **Application API (`backend/app/`)**: FastAPI modular services enforcing authentication, RBAC, tenant isolation, idempotency, structured JSON logging with correlation IDs, security headers, and rate limiting.
- **Double-Entry Financial Engine (`services/ledger_service.py` & `transaction_service.py`)**: All shop transactions post atomic balanced journal entries in integer minor units (`BigInteger`). Posted entries are immutable; corrections use mirror reversals.
- **Persistence (`PostgreSQL` / `SQLite` dev)**: Normalized tenant-scoped relational schema with Alembic migrations (`0001_initial`, `0002_postgres_rls` for PostgreSQL Row-Level Security).
- **Async Processing (`workers/celery_app.py`, `tasks.py`)**: Transactional outbox table (`outbox_events`) + Celery & Redis workers for outbox processing and scheduled intelligence refreshes.
- **Provider Adapters**:
  - AI Advisor (`ClaudeProviderAdapter` + built-in deterministic grounded analyst fallback)
  - M-Pesa Daraja (`mpesa_service.py` with HMAC webhook verification)
  - Email / SMS (`notification_service.py`)
  - Report Rendering (ReportLab PDF, OpenPyXL `.xlsx`, UTF-8 BOM CSV)
