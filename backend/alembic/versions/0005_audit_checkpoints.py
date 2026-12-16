"""
@file backend/alembic/versions/0005_audit_checkpoints.py
@description Signed checkpoints of the audit chain (Z5, ADR-064): the
checkpoint_mac column of audit_chain.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-02
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0005"
down_revision: Union[str, Sequence[str], None] = "0004"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built with create_all from these models has it already.
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("audit_chain")}
    if "checkpoint_mac" not in columns:
        op.add_column(
            "audit_chain", sa.Column("checkpoint_mac", sa.String(length=64), nullable=True)
        )


def downgrade() -> None:
    op.drop_column("audit_chain", "checkpoint_mac")
