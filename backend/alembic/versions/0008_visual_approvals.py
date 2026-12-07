"""
@file backend/alembic/versions/0008_visual_approvals.py
@description Remember whether an action requires a visual approval.
"""

import sqlalchemy as sa

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("approvals")}
    if "requires_screen" not in columns:
        op.add_column(
            "approvals",
            sa.Column("requires_screen", sa.Boolean(), nullable=False, server_default=sa.false()),
        )
        op.execute(
            "UPDATE approvals SET requires_screen = TRUE WHERE decision IS NULL AND UPPER(risk) = 'HIGH'"
        )


def downgrade() -> None:
    op.drop_column("approvals", "requires_screen")
