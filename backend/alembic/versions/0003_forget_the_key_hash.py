"""
@file backend/alembic/versions/0003_forget_the_key_hash.py
@description Forget the hash of the access key kept in `users.hashed_password`.

The first login wrote the SHA-256 of AEHUB_SECRET_KEY there, without salt,
and nothing ever read it: login compares the key itself (app/api/auth.py).
A copy of the database (a backup, a dump) was enough to try keys offline,
without the limit on wrong keys (ADR-055). The column stays, since it is
required, and holds "!", which no key hashes to (Z5, ADR-057).

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-02
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

NO_PASSWORD = "!"


def upgrade() -> None:
    """Every stored hash becomes the mark of no password."""
    op.execute(f"UPDATE users SET hashed_password = '{NO_PASSWORD}'")


def downgrade() -> None:
    """Nothing to restore: the hashes were never read."""
