import os
from datetime import timedelta
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.core.config import Settings, settings, validate_production_settings
from app.core.database import clear_tenant_context, set_tenant_context
from app.core.security import utcnow
from app.models.entities import BillingInvoice, Business, Customer, MpesaTransaction, Subscription, UserSession


def test_rls_migration_is_strictly_fail_closed_with_force_rls():
    """Verifies 0002 and 0004 RLS migrations have ZERO fail-open or app.bypass_rls GUC predicates."""
    mig_dir = Path(__file__).resolve().parents[1] / "migrations" / "versions"
    src_0002 = (mig_dir / "0002_postgres_rls.py").read_text(encoding="utf-8")
    src_0004 = (mig_dir / "0004_remove_rls_bypass_guc.py").read_text(encoding="utf-8")

    for src in (src_0002, src_0004):
        assert "FORCE ROW LEVEL SECURITY" in src
        assert "WITH CHECK" in src
        assert "journal_lines" in src
        # Fail-open clauses and application-settable bypass GUCs must NEVER appear in RLS SQL
        assert "current_setting('app.current_business_id', true) IS NULL" not in src
        assert "current_setting('app.current_business_id', true) = ''" not in src
        assert "current_setting('app.bypass_rls'" not in src

    assert "SECURITY DEFINER" in src_0004
    assert "dukapilot_resolve_billing_invoice_business" in src_0004
    assert "dukapilot_resolve_mpesa_conversation_business" in src_0004


def test_cookie_only_browser_auth_csrf_and_session_lifecycle(client, db_session):
    """Proves cookie-authenticated mutations strictly enforce CSRF, and session revocation/expiry blocks both cookie & Bearer."""
    # Register user and login using cookie jar (no Authorization header!)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "csrf.owner@dukapilot.co.ke", "full_name": "CSRF Owner", "password": "StrongPassword2027!"},
    )
    assert reg.status_code == 201

    login_res = client.post(
        "/api/v1/auth/login",
        json={"email": "csrf.owner@dukapilot.co.ke", "password": "StrongPassword2027!"},
    )
    assert login_res.status_code == 200
    bearer_token = login_res.json()["access_token"]
    session_cookie = login_res.cookies.get(settings.cookie_name)
    csrf_cookie = login_res.cookies.get(settings.csrf_cookie_name)
    assert session_cookie
    assert csrf_cookie

    # 1. Safe GET works with HTTP-only session cookie alone
    me_res = client.get("/api/v1/auth/me")
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "csrf.owner@dukapilot.co.ke"

    # 2. Cookie-authenticated POST WITHOUT X-CSRF-Token MUST be rejected (403)
    no_csrf = client.post("/api/v1/businesses", json={"name": "Blocked Shop", "currency": "KES"})
    assert no_csrf.status_code == 403

    # 3. Cookie-authenticated POST WITH wrong X-CSRF-Token MUST be rejected (403)
    bad_csrf = client.post(
        "/api/v1/businesses",
        json={"name": "Blocked Shop 2", "currency": "KES"},
        headers={"X-CSRF-Token": "forged-token-value"},
    )
    assert bad_csrf.status_code == 403

    # 4. Cookie-authenticated POST WITH matching X-CSRF-Token succeeds (201)
    good_csrf = client.post(
        "/api/v1/businesses",
        json={"name": "Verified Cookie Shop", "currency": "KES"},
        headers={"X-CSRF-Token": csrf_cookie},
    )
    assert good_csrf.status_code == 201
    bid = good_csrf.json()["id"]

    # 5. Strong CSP and security headers are present on responses
    assert "default-src 'self'" in good_csrf.headers.get("Content-Security-Policy", "")
    assert good_csrf.headers.get("X-Frame-Options") == "DENY"
    assert good_csrf.headers.get("X-Content-Type-Options") == "nosniff"

    # 6. Cookie-authenticated PATCH without CSRF rejected (403), with CSRF succeeds (200)
    patch_no_csrf = client.patch(f"/api/v1/businesses/{bid}", json={"location": "Mombasa"})
    assert patch_no_csrf.status_code == 403
    patch_ok = client.patch(
        f"/api/v1/businesses/{bid}",
        json={"location": "Mombasa"},
        headers={"X-CSRF-Token": csrf_cookie},
    )
    assert patch_ok.status_code == 200

    # 7. Cookie-authenticated logout without CSRF rejected (403); with CSRF revokes session across BOTH cookie & Bearer!
    logout_no_csrf = client.post("/api/v1/auth/logout")
    assert logout_no_csrf.status_code == 403

    logout_ok = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_cookie})
    assert logout_ok.status_code == 200

    # Both revoked cookie AND Bearer JWT referencing that session MUST fail with 401!
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bearer_token}"}).status_code == 401

    # 8. Expired session MUST fail with 401 on both cookie and Bearer
    login2 = client.post(
        "/api/v1/auth/login",
        json={"email": "csrf.owner@dukapilot.co.ke", "password": "StrongPassword2027!"},
    )
    assert login2.status_code == 200
    bearer2 = login2.json()["access_token"]
    sess = db_session.query(UserSession).filter_by(is_revoked=False).order_by(UserSession.created_at.desc()).first()
    sess.expires_at = utcnow() - timedelta(minutes=5)
    db_session.commit()
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {bearer2}"}).status_code == 401


def test_frontend_api_client_has_zero_localstorage_token_persistence():
    """Verifies browser auth strictly uses HTTP-only cookies + CSRF header with no localStorage token storage."""
    api_js = Path(__file__).resolve().parents[2] / "frontend" / "lib" / "api.js"
    src = api_js.read_text(encoding="utf-8")
    assert "localStorage" not in src
    assert "dukapilot_token" not in src
    assert "X-CSRF-Token" in src
    assert 'credentials: "include"' in src


def test_api_process_has_no_privileged_database_access():
    """Proves privileged BYPASSRLS sessions are structurally unavailable to the API module & container."""
    import app.core.database as db_mod

    # 1. Core database module used by FastAPI routes MUST NOT construct or export a system/BYPASSRLS engine
    assert not hasattr(db_mod, "system_engine")
    assert not hasattr(db_mod, "SystemSessionLocal")
    assert not hasattr(db_mod, "get_system_session")

    # 2. No HTTP API route module may import the worker-only privileged database module
    api_dir = Path(__file__).resolve().parents[1] / "app" / "api"
    for py_file in api_dir.glob("*.py"):
        src = py_file.read_text(encoding="utf-8")
        assert "system_db" not in src, f"{py_file.name} must never import app.workers.system_db"
        assert "get_worker_system_session" not in src

    # 3. Docker Compose API container (`backend`) MUST NOT receive SYSTEM_DATABASE_URL or MIGRATION_DATABASE_URL
    repo_root = Path(__file__).resolve().parents[2]
    compose_txt = (repo_root / "docker-compose.yml").read_text(encoding="utf-8")
    backend_block = "\n".join(
        ln for ln in compose_txt.split("  backend:")[1].split("  worker:")[0].splitlines() if not ln.lstrip().startswith("#")
    )
    assert "SYSTEM_DATABASE_URL" not in backend_block
    assert "MIGRATION_DATABASE_URL" not in backend_block
    assert "PROCESS_ROLE: api" in backend_block

    # 4. Production Docker Compose file must require explicit secrets with zero fallback passwords
    prod_compose = (repo_root / "docker-compose.prod.yml").read_text(encoding="utf-8")
    prod_backend = "\n".join(
        ln for ln in prod_compose.split("  backend:")[1].split("  worker:")[0].splitlines() if not ln.lstrip().startswith("#")
    )
    assert "SYSTEM_DATABASE_URL" not in prod_backend
    assert "MIGRATION_DATABASE_URL" not in prod_backend
    assert "change_in_prod" not in prod_compose
    assert "dev-secret" not in prod_compose


def test_production_config_guard_refuses_weak_defaults():
    """Verifies production startup enforces secrets, role separation, non-default DB passwords, and HTTPS callbacks."""
    unsafe = Settings(environment="production", cookie_secure=False)
    with pytest.raises(RuntimeError, match="Unsafe production configuration"):
        validate_production_settings(unsafe)

    base_safe = dict(
        environment="production",
        process_role="api",
        secret_key="a" * 48,
        mpesa_webhook_secret="b" * 32,
        billing_webhook_secret="c" * 32,
        cookie_secure=True,
        seed_demo_on_startup=False,
        database_url="postgresql+psycopg://dukapilot_app:UniqueStrongAppPw99!@db:5432/dukapilot",
    )
    validate_production_settings(Settings(**base_safe))

    # API process with SYSTEM_DATABASE_URL injected MUST fail fast!
    with pytest.raises(RuntimeError, match="must NOT receive SYSTEM_DATABASE_URL"):
        validate_production_settings(
            Settings(
                **base_safe,
                system_database_url="postgresql+psycopg://dukapilot_system:UniqueSysPw99!@db:5432/dukapilot",
            )
        )

    # API process connecting as privileged DB owner/system role MUST fail fast!
    with pytest.raises(RuntimeError, match="dedicated NOBYPASSRLS role"):
        validate_production_settings(
            Settings(
                **{**base_safe, "database_url": "postgresql+psycopg://dukapilot_system:UniquePw99!@db:5432/dukapilot"}
            )
        )

    # Placeholder password in DATABASE_URL MUST fail fast!
    with pytest.raises(RuntimeError, match="development placeholder password"):
        validate_production_settings(
            Settings(
                **{**base_safe, "database_url": "postgresql+psycopg://dukapilot_app:dukapilot_app_change_in_prod@db:5432/dukapilot"}
            )
        )

    # Worker process MUST have a distinct SYSTEM_DATABASE_URL
    with pytest.raises(RuntimeError, match="requires SYSTEM_DATABASE_URL"):
        validate_production_settings(Settings(**{**base_safe, "process_role": "worker"}))
    validate_production_settings(
        Settings(
            **{**base_safe, "process_role": "worker"},
            system_database_url="postgresql+psycopg://dukapilot_system:UniqueStrongSysPw99!@db:5432/dukapilot",
        )
    )

    # Active Daraja config without HTTPS or strong MPESA_CALLBACK_TOKEN MUST fail fast!
    with pytest.raises(RuntimeError, match="MPESA_CALLBACK_TOKEN"):
        validate_production_settings(
            Settings(
                **base_safe,
                mpesa_consumer_key="live-key",
                mpesa_consumer_secret="live-sec",
                mpesa_initiator_name="init",
                mpesa_security_credential="cred",
                mpesa_result_url="https://api.dukapilot.co.ke/api/v1/mpesa/daraja/callback",
                mpesa_callback_token="",
            )
        )
    with pytest.raises(RuntimeError, match="HTTPS"):
        validate_production_settings(
            Settings(
                **base_safe,
                mpesa_consumer_key="live-key",
                mpesa_consumer_secret="live-sec",
                mpesa_passkey="live-pass",
                mpesa_stk_callback_url="http://insecure.example.com/callback",
            )
        )


def test_session_tenant_context_persists_across_commits(db_session):
    """Verifies session.info retains tenant_business_id across commits and clears cleanly."""
    set_tenant_context(db_session, "biz-tenant-1")
    assert db_session.info.get("tenant_business_id") == "biz-tenant-1"
    db_session.commit()
    assert db_session.info.get("tenant_business_id") == "biz-tenant-1"
    clear_tenant_context(db_session)
    assert "tenant_business_id" not in db_session.info


@pytest.mark.skipif(not os.getenv("PG_APP_URL"), reason="Requires live PostgreSQL non-superuser PG_APP_URL (executed in CI postgres-rls job)")
def test_live_postgres_fail_closed_rls_under_non_superuser_role():
    """Direct PostgreSQL integration test proving dukapilot_app cannot bypass RLS even via custom GUCs."""
    sys_url = os.environ.get("PG_SYS_URL") or os.environ["PG_ADMIN_URL"]
    app_url = os.environ["PG_APP_URL"]

    sys_engine = create_engine(sys_url, future=True)
    app_engine = create_engine(app_url, future=True)
    SysSession = sessionmaker(bind=sys_engine, autoflush=False, autocommit=False)
    AppSession = sessionmaker(bind=app_engine, autoflush=False, autocommit=False)

    # Confirm dukapilot_app is NOT superuser and does NOT have rolbypassrls
    with app_engine.connect() as conn:
        row = conn.execute(
            text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
        ).fetchone()
        assert row is not None
        assert row[0] is False, "Runtime DB role must NOT be superuser!"
        assert row[1] is False, "Runtime DB role must NOT have BYPASSRLS!"

    # If dedicated dukapilot_system role is provided, confirm it is non-superuser with BYPASSRLS
    if os.getenv("PG_SYS_URL"):
        with sys_engine.connect() as conn:
            sys_row = conn.execute(
                text("SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user")
            ).fetchone()
            assert sys_row is not None
            assert sys_row[0] is False, "System worker DB role should NOT be superuser!"
            assert sys_row[1] is True, "System worker DB role must have BYPASSRLS!"

    # Seed two distinct tenants via privileged system session (no app.bypass_rls GUC exists!)
    sys_db = SysSession()
    try:
        biz_a = Business(name="PG Tenant Alpha", currency="KES")
        biz_b = Business(name="PG Tenant Beta", currency="KES")
        sys_db.add_all([biz_a, biz_b])
        sys_db.flush()
        cust_a = Customer(business_id=biz_a.id, name="Alpha Customer", phone="+254700000010")
        cust_b = Customer(business_id=biz_b.id, name="Beta Customer", phone="+254700000020")
        sub_b = Subscription(business_id=biz_b.id, plan_code="free", status="active")
        sys_db.add(sub_b)
        sys_db.flush()
        inv_b = BillingInvoice(
            business_id=biz_b.id,
            subscription_id=sub_b.id,
            invoice_number="INV-PG-RLS-BETA-01",
            plan_code="growth",
            amount_minor=39900,
            currency="KES",
            status="pending_payment",
        )
        mp_b = MpesaTransaction(
            business_id=biz_b.id,
            mpesa_receipt="SJRPGCONV01",
            amount_minor=120000,
            verification_status="verification_pending",
            conversation_id="AG_PG_RLS_CONV_BETA_01",
        )
        sys_db.add_all([cust_a, cust_b, inv_b, mp_b])
        sys_db.commit()
        biz_a_id, biz_b_id, cust_b_id, inv_b_id = biz_a.id, biz_b.id, cust_b.id, inv_b.id
    finally:
        sys_db.close()

    app_db = AppSession()
    try:
        # 1. Missing tenant context MUST FAIL CLOSED (0 rows visible!)
        rows_no_ctx = app_db.query(Customer).all()
        assert len(rows_no_ctx) == 0

        # 2. CRITICAL: Attempting to set app.bypass_rls = 'true' as dukapilot_app MUST STILL RETURN 0 ROWS!
        app_db.execute(text("SELECT set_config('app.bypass_rls', 'true', true)"))
        rows_bypass_attempt = app_db.query(Customer).all()
        assert len(rows_bypass_attempt) == 0, "app.bypass_rls GUC must NEVER bypass RLS!"
        app_db.rollback()

        # 3. Narrow SECURITY DEFINER lookup & aggregate functions work strictly as dukapilot_app
        #    WITHOUT granting direct table read access to Tenant Beta rows!
        resolved_inv_biz = app_db.execute(
            text("SELECT dukapilot_resolve_billing_invoice_business(:inv)"),
            {"inv": "INV-PG-RLS-BETA-01"},
        ).scalar()
        assert resolved_inv_biz == biz_b_id

        resolved_inv_by_id = app_db.execute(
            text("SELECT dukapilot_resolve_billing_invoice_business_by_id(:iid)"),
            {"iid": inv_b_id},
        ).scalar()
        assert resolved_inv_by_id == biz_b_id

        resolved_mp_biz = app_db.execute(
            text("SELECT dukapilot_resolve_mpesa_conversation_business(:conv)"),
            {"conv": "AG_PG_RLS_CONV_BETA_01"},
        ).scalar()
        assert resolved_mp_biz == biz_b_id

        admin_metrics = app_db.execute(text("SELECT dukapilot_platform_admin_metrics()")).scalar()
        assert isinstance(admin_metrics, dict)
        assert "plans_breakdown" in admin_metrics and "total_txs" in admin_metrics

        assert app_db.query(BillingInvoice).all() == []
        assert app_db.query(Subscription).all() == []
        assert app_db.query(MpesaTransaction).all() == []

        # 4. Setting Tenant A context shows ONLY Tenant A rows — even if app.bypass_rls is set!
        set_tenant_context(app_db, biz_a_id)
        app_db.execute(text("SELECT set_config('app.bypass_rls', 'true', true)"))
        rows_a = app_db.query(Customer).all()
        assert [c.name for c in rows_a] == ["Alpha Customer"]

        # 5. After commit(), after_begin listener MUST preserve Tenant A context on next transaction!
        app_db.add(Customer(business_id=biz_a_id, name="Alpha Second", phone="+254700000011"))
        app_db.commit()
        rows_a_after_commit = app_db.query(Customer).all()
        assert len(rows_a_after_commit) == 2
        assert all(c.business_id == biz_a_id for c in rows_a_after_commit)

        # 6. Cross-tenant UPDATE and DELETE targeting Tenant B under Tenant A context MUST affect 0 rows!
        upd_count = app_db.query(Customer).filter_by(id=cust_b_id).update({"name": "Hacked"})
        assert upd_count == 0
        del_count = app_db.query(Customer).filter_by(id=cust_b_id).delete()
        assert del_count == 0
        app_db.commit()

        # 7. Cross-tenant INSERT into Tenant B under Tenant A context MUST be rejected by PostgreSQL WITH CHECK!
        app_db.add(Customer(business_id=biz_b_id, name="Injected Cross-Tenant"))
        with pytest.raises(Exception):
            app_db.commit()
        app_db.rollback()
    finally:
        app_db.close()

    # 8. Live PostgreSQL 16 concurrency & ledger integrity under dukapilot_app (NOBYPASSRLS)
    from concurrent.futures import ThreadPoolExecutor
    from datetime import datetime, timezone
    from types import SimpleNamespace

    from app.models.entities import Product, User
    from app.services.business_service import create_business_with_defaults
    from app.services.inventory_service import create_product
    from app.services.ledger_service import compute_account_balances
    from app.services.transaction_service import record_business_transaction

    seed_app_db = AppSession()
    try:
        owner = User(email="pg.conc.owner@dukapilot.co.ke", full_name="PG Owner", password_hash="x")
        seed_app_db.add(owner)
        seed_app_db.commit()
        seed_app_db.refresh(owner)

        pg_biz = create_business_with_defaults(
            seed_app_db,
            owner=owner,
            name="PG Concurrent Shop",
            currency="KES",
        )
        pg_prod = create_product(
            seed_app_db,
            business=pg_biz,
            user_id=owner.id,
            payload=SimpleNamespace(
                name="PG Flour 2kg",
                sku="PG-FLR-2",
                barcode="",
                category="Staples",
                unit="pkt",
                purchase_cost_minor=15000,
                selling_price_minor=20000,
                quantity_on_hand=5,
                low_stock_threshold=2,
            ),
        )
        pg_bid, pg_pid, pg_uid = pg_biz.id, pg_prod["id"], owner.id
    finally:
        seed_app_db.close()

    def pg_cashier_sell(qty: int):
        s = AppSession()
        try:
            set_tenant_context(s, pg_bid)
            b = s.get(Business, pg_bid)
            tx = record_business_transaction(
                s,
                business=b,
                user_id=pg_uid,
                user_role="cashier",
                payload=SimpleNamespace(
                    tx_type="cash_sale",
                    amount_minor=qty * 20000,
                    tx_date=datetime.now(timezone.utc).date(),
                    payment_method="cash",
                    account_id=None,
                    counter_account_id=None,
                    expense_category_id=None,
                    customer_id=None,
                    credit_sale_id=None,
                    supplier_id=None,
                    supplier_invoice_id=None,
                    product_id=pg_pid,
                    quantity=qty,
                    unit_cost_minor=None,
                    due_date=None,
                    invoice_number=None,
                    mpesa_reference=None,
                    verification_status="confirmed",
                    description="PG concurrent sale",
                    reference=None,
                    source="web",
                    client_operation_id=None,
                ),
                commit=True,
            )
            return ("ok", tx.id)
        except Exception as exc:
            s.rollback()
            return ("err", str(exc))
        finally:
            s.close()

    with ThreadPoolExecutor(max_workers=2) as pool:
        r1 = pool.submit(pg_cashier_sell, 3)
        r2 = pool.submit(pg_cashier_sell, 3)
        outcomes = [r1.result(), r2.result()]

    assert sum(1 for o in outcomes if o[0] == "ok") == 1
    assert sum(1 for o in outcomes if o[0] == "err") == 1

    check_db = AppSession()
    try:
        set_tenant_context(check_db, pg_bid)
        p_final = check_db.get(Product, pg_pid)
        assert p_final.quantity_on_hand == 2
        bals = compute_account_balances(check_db, pg_bid)
        assert sum(b["debit_minor"] for b in bals) == sum(b["credit_minor"] for b in bals)
        inv_bal = next(b["balance_minor"] for b in bals if b["code"] == "1200")
        assert inv_bal == 2 * 15000
    finally:
        check_db.close()
        sys_engine.dispose()
        app_engine.dispose()
