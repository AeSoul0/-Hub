"""
@file backend/alembic/versions/0004_vault_secrets.py
@description The table of the keys changed from the Control Plane, encrypted
under AEHUB_VAULT_KEY (Z5, ADR-059).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-02
"""

from typing import Sequence, Union

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: Union[str, Sequence[str], None] = "0003"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # A database built with create_all before migrations (startup of older
    # releases, and the test that copies it) may have it already.
    if "vault_secrets" in sa.inspect(op.get_bind()).get_table_names():
        return
    op.create_table(
        "vault_secrets",
        sa.Column("name", sa.String(length=64), nullable=False),
        sa.Column("sealed", sa.LargeBinary(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("name"),
    )


def downgrade() -> None:
    op.drop_table("vault_secrets")
