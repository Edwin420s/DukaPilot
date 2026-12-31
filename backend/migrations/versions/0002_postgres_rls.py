"""PostgreSQL Row-Level Security (RLS) policies for tenant isolation."""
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
    "mpesa_transactions",
    "sync_operations",
    "idempotency_records",
    "report_exports",
    "subscriptions",
    "billing_invoices",
    "outbox_events",
]


def upgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in TENANT_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY {table}_tenant_isolation ON {table}
            USING (
                current_setting('app.current_business_id', true) IS NULL
                OR current_setting('app.current_business_id', true) = ''
                OR business_id = current_setting('app.current_business_id', true)
            );
            """
        )


def downgrade():
    bind = op.get_bind()
    if bind.dialect.name != "postgresql":
        return
    for table in TENANT_TABLES:
        op.execute(f"DROP POLICY IF EXISTS {table}_tenant_isolation ON {table};")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;")
