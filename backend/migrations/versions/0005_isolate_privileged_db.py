"""Install narrow SECURITY DEFINER helpers so the API process never needs SYSTEM_DATABASE_URL."""

from alembic import op

revision = "0005_isolate_privileged_db"
down_revision = "0004_rls_security_definer"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # 1. Narrow lookup for admin invoice settlement: returns ONLY business_id for a single invoice UUID
    op.execute(
        """
        CREATE OR REPLACE FUNCTION dukapilot_resolve_billing_invoice_business_by_id(p_invoice_id VARCHAR)
        RETURNS VARCHAR
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT business_id
            FROM billing_invoices
            WHERE id = p_invoice_id
            LIMIT 1;
        $$;
        """
    )

    # 2. Narrow read-only operational aggregate metrics for Platform Administration (ZERO ledger/customer PII!)
    op.execute(
        """
        CREATE OR REPLACE FUNCTION dukapilot_platform_admin_metrics()
        RETURNS JSONB
        LANGUAGE sql
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT jsonb_build_object(
                'total_txs', (SELECT COUNT(*) FROM business_transactions),
                'pending_outbox', (SELECT COUNT(*) FROM outbox_events WHERE status = 'pending'),
                'failed_syncs', (SELECT COUNT(*) FROM sync_operations WHERE status <> 'confirmed'),
                'mrr_minor', COALESCE((SELECT SUM(price_minor_monthly) FROM subscriptions WHERE status = 'active'), 0),
                'plans_breakdown', COALESCE(
                    (SELECT jsonb_object_agg(plan_code, cnt) FROM (
                        SELECT plan_code, COUNT(*) AS cnt FROM subscriptions GROUP BY plan_code
                    ) s),
                    '{}'::jsonb
                ),
                'ai_runs_count', (SELECT COUNT(*) FROM model_runs),
                'ai_tokens_total', COALESCE((SELECT SUM(prompt_tokens + completion_tokens) FROM model_runs), 0),
                'ai_blocked', (SELECT COUNT(*) FROM model_runs WHERE status = 'blocked'),
                'org_subscriptions', COALESCE(
                    (SELECT jsonb_object_agg(business_id, jsonb_build_object('plan_code', plan_code, 'status', status))
                     FROM subscriptions),
                    '{}'::jsonb
                ),
                'recent_audit_events', COALESCE(
                    (SELECT jsonb_agg(row_to_json(a)) FROM (
                        SELECT id, business_id, action, resource_type, created_at
                        FROM audit_events
                        ORDER BY created_at DESC
                        LIMIT 30
                    ) a),
                    '[]'::jsonb
                )
            );
        $$;
        """
    )

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dukapilot_app') THEN
                REVOKE ALL ON FUNCTION dukapilot_resolve_billing_invoice_business_by_id(VARCHAR) FROM PUBLIC;
                REVOKE ALL ON FUNCTION dukapilot_platform_admin_metrics() FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION dukapilot_resolve_billing_invoice_business_by_id(VARCHAR) TO dukapilot_app;
                GRANT EXECUTE ON FUNCTION dukapilot_platform_admin_metrics() TO dukapilot_app;
            END IF;
        END
        $$;
        """
    )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("DROP FUNCTION IF EXISTS dukapilot_platform_admin_metrics();")
    op.execute("DROP FUNCTION IF EXISTS dukapilot_resolve_billing_invoice_business_by_id(VARCHAR);")
