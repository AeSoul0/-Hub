"""
@file backend/alembic/versions/0006_device_credentials.py
@description Named device credentials and the sessions they authorize.
"""

import sqlalchemy as sa

from alembic import op
from app.domain.models.identity import DeviceCredential

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    DeviceCredential.__table__.create(bind, checkfirst=True)
    columns = {column["name"] for column in sa.inspect(bind).get_columns("sessions")}
    if "device_id" not in columns:
        op.add_column("sessions", sa.Column("device_id", sa.String(), nullable=True))
        op.create_foreign_key(
            "fk_sessions_device_id", "sessions", "device_credentials", ["device_id"], ["id"]
        )
        op.create_index("ix_sessions_device_id", "sessions", ["device_id"])


def downgrade() -> None:
    op.drop_index("ix_sessions_device_id", table_name="sessions")
    op.drop_column("sessions", "device_id")
    op.drop_table("device_credentials")
