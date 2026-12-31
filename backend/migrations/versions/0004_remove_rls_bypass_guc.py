"""Remove any legacy app.bypass_rls GUC predicate and install narrow SECURITY DEFINER webhook lookup functions."""

from alembic import op

revision = "0004_rls_security_definer"
down_revision = "0003_payment_hardening"
branch_labels = None
depends_on = None

TENANT_TABLES = [
    "financial_accounts",
    "accounting_periods",
    "journal_entries",
    "expense_categories",
    "customers",
    "suppliers",
    "products",
    "business_transactions",
    "credit_sales",
    "customer_payments",
    "supplier_invoices",
    "supplier_payments",
    "stock_movements",
    "reconciliations",
    "attachments",
    "recommendations",
    "model_runs",
    "notifications",
    "notification_preferences",
    "mpesa_transactions",
    "sync_operations",
    "idempotency_records",
    "report_exports",
    "subscriptions",
    "billing_invoices",
    "audit_events",
    "outbox_events",
]


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    # Ensure existing PostgreSQL databases upgraded from older 0002 drop any app.bypass_rls policy clauses
    strict_pred = """(
        NULLIF(current_setting('app.current_business_id', true), '') IS NOT NULL
        AND business_id = current_setting('app.current_business_id', true)
    )"""
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_allow ON {table};")
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table};")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            FOR ALL
            USING {strict_pred}
            WITH CHECK {strict_pred};
            """
        )

    jl_pred = """(
        NULLIF(current_setting('app.current_business_id', true), '') IS NOT NULL
        AND EXISTS (
            SELECT 1 FROM journal_entries je
            WHERE je.id = journal_lines.entry_id
              AND je.business_id = current_setting('app.current_business_id', true)
        )
    )"""
    op.execute("ALTER TABLE journal_lines ENABLE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE journal_lines FORCE ROW LEVEL SECURITY;")
    op.execute("DROP POLICY IF EXISTS journal_lines_tenant_isolation ON journal_lines;")
    op.execute(
        f"""
        CREATE POLICY journal_lines_tenant_isolation ON journal_lines
        FOR ALL
        USING {jl_pred}
        WITH CHECK {jl_pred};
        """
    )

    # Narrow SECURITY DEFINER functions returning ONLY the owning business_id for verified webhook routing.
    # Owned by migration owner (which has BYPASSRLS on Postgres) with pinned search_path.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION dukapilot_resolve_billing_invoice_business(p_invoice_number VARCHAR)
        RETURNS VARCHAR
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT business_id FROM billing_invoices WHERE invoice_number = p_invoice_number LIMIT 1;
        $$;
        """
    )
    op.execute(
        """
        CREATE OR REPLACE FUNCTION dukapilot_resolve_mpesa_conversation_business(p_conversation_id VARCHAR)
        RETURNS VARCHAR
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = public, pg_temp
        AS $$
            SELECT business_id
            FROM mpesa_transactions
            WHERE conversation_id = p_conversation_id OR originator_conversation_id = p_conversation_id
            LIMIT 1;
        $$;
        """
    )
    # Grant execute strictly to dukapilot_app if that role exists
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'dukapilot_app') THEN
                REVOKE ALL ON FUNCTION dukapilot_resolve_billing_invoice_business(VARCHAR) FROM PUBLIC;
                REVOKE ALL ON FUNCTION dukapilot_resolve_mpesa_conversation_business(VARCHAR) FROM PUBLIC;
                GRANT EXECUTE ON FUNCTION dukapilot_resolve_billing_invoice_business(VARCHAR) TO dukapilot_app;
                GRANT EXECUTE ON FUNCTION dukapilot_resolve_mpesa_conversation_business(VARCHAR) TO dukapilot_app;
            END IF;
        END
        $$;
        """
    )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("DROP FUNCTION IF EXISTS dukapilot_resolve_mpesa_conversation_business(VARCHAR);")
    op.execute("DROP FUNCTION IF EXISTS dukapilot_resolve_billing_invoice_business(VARCHAR);")
