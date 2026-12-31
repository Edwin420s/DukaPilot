"""Add Daraja verification tracking, billing checkout fields, and outbox error metadata."""

import sqlalchemy as sa
from alembic import op

revision = "0003_billing_mpesa_outbox_hardening"
down_revision = "0002_postgres_rls"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("mpesa_transactions") as batch_op:
        batch_op.add_column(sa.Column("conversation_id", sa.String(120), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("originator_conversation_id", sa.String(120), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("mismatch_reason", sa.Text(), nullable=False, server_default=""))

    with op.batch_alter_table("billing_invoices") as batch_op:
        batch_op.add_column(sa.Column("checkout_request_id", sa.String(120), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("payment_reference", sa.String(120), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("payer_phone", sa.String(32), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("provider_payload_json", sa.Text(), nullable=False, server_default="{}"))
        batch_op.add_column(sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))

    with op.batch_alter_table("outbox_events") as batch_op:
        batch_op.add_column(sa.Column("last_error", sa.Text(), nullable=False, server_default=""))


def downgrade():
    with op.batch_alter_table("outbox_events") as batch_op:
        batch_op.drop_column("last_error")

    with op.batch_alter_table("billing_invoices") as batch_op:
        batch_op.drop_column("expires_at")
        batch_op.drop_column("provider_payload_json")
        batch_op.drop_column("payer_phone")
        batch_op.drop_column("payment_reference")
        batch_op.drop_column("checkout_request_id")

    with op.batch_alter_table("mpesa_transactions") as batch_op:
        batch_op.drop_column("mismatch_reason")
        batch_op.drop_column("verified_at")
        batch_op.drop_column("originator_conversation_id")
        batch_op.drop_column("conversation_id")
