"""
@file backend/alembic/versions/0007_notifications.py
@description Persistent scheduled notifications and per-client receipts.
"""

from alembic import op
from app.domain.models.notification import Notification, NotificationReceipt

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    Notification.__table__.create(bind, checkfirst=True)
    NotificationReceipt.__table__.create(bind, checkfirst=True)


def downgrade() -> None:
    op.drop_table("notification_receipts")
    op.drop_table("notifications")
