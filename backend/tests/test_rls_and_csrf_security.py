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


def test_production_config_guard_refuses_weak_defaults():
    """Verifies production startup refuses default secrets or insecure cookies."""
    unsafe = Settings(environment="production", cookie_secure=False)
    with pytest.raises(RuntimeError, match="Unsafe production configuration"):
        validate_production_settings(unsafe)

    safe = Settings(
        environment="production",
        secret_key="a" * 48,
        mpesa_webhook_secret="b" * 32,
        billing_webhook_secret="c" * 32,
        cookie_secure=True,
    )
    validate_production_settings(safe)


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
        biz_a_id, biz_b_id, cust_b_id = biz_a.id, biz_b.id, cust_b.id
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

        # 3. Narrow SECURITY DEFINER lookup functions return ONLY business_id for unauthenticated callbacks
        #    without granting dukapilot_app direct table read access to Tenant Beta rows!
        resolved_inv_biz = app_db.execute(
            text("SELECT dukapilot_resolve_billing_invoice_business(:inv)"),
            {"inv": "INV-PG-RLS-BETA-01"},
        ).scalar()
        assert resolved_inv_biz == biz_b_id

        resolved_mp_biz = app_db.execute(
            text("SELECT dukapilot_resolve_mpesa_conversation_business(:conv)"),
            {"conv": "AG_PG_RLS_CONV_BETA_01"},
        ).scalar()
        assert resolved_mp_biz == biz_b_id

        assert app_db.query(BillingInvoice).all() == []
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
        sys_engine.dispose()
        app_engine.dispose()
