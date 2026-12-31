"""Fail-closed PostgreSQL Row-Level Security (RLS) policies with ZERO session-variable bypass escape hatch."""

from alembic import op

revision = "0002_postgres_rls"
down_revision = "0001_initial"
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


def _fail_closed_predicate() -> str:
    """Strictly fail-closed tenant predicate: no GUC bypass flag exists; empty/missing context denies all rows."""
    return """(
        NULLIF(current_setting('app.current_business_id', true), '') IS NOT NULL
        AND business_id = current_setting('app.current_business_id', true)
    )"""


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    predicate = _fail_closed_predicate()
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY;")
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table};")
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_allow ON {table};")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            FOR ALL
            USING {predicate}
            WITH CHECK {predicate};
            """
        )

    jl_predicate = """(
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
        USING {jl_predicate}
        WITH CHECK {jl_predicate};
        """
    )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return

    op.execute("DROP POLICY IF EXISTS journal_lines_tenant_isolation ON journal_lines;")
    op.execute("ALTER TABLE journal_lines NO FORCE ROW LEVEL SECURITY;")
    op.execute("ALTER TABLE journal_lines DISABLE ROW LEVEL SECURITY;")

    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_allow ON {table};")
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
