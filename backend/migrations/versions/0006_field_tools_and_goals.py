"""Add weekly shop goals, Kenya KRA PIN, and explicit benchmark opt-in to businesses."""

import sqlalchemy as sa
from alembic import op

revision = "0006_field_tools_and_goals"
down_revision = "0005_isolate_privileged_db"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("businesses") as batch_op:
        batch_op.add_column(
            sa.Column("weekly_sales_goal_minor", sa.BigInteger(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("weekly_profit_goal_minor", sa.BigInteger(), nullable=False, server_default="0")
        )
        batch_op.add_column(
            sa.Column("kra_pin", sa.String(length=32), nullable=False, server_default="")
        )
        batch_op.add_column(
            sa.Column("benchmark_opt_in", sa.Boolean(), nullable=False, server_default=sa.text("false"))
        )


def downgrade():
    with op.batch_alter_table("businesses") as batch_op:
        batch_op.drop_column("benchmark_opt_in")
        batch_op.drop_column("kra_pin")
        batch_op.drop_column("weekly_profit_goal_minor")
        batch_op.drop_column("weekly_sales_goal_minor")
