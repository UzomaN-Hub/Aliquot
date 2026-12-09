"""An index for the audit log screen (PAGES 34, decision 044).

Revision ID: 0020
Revises: 0019
Created: 2026-12-07

The screen reads a lab's entries newest first, 50 at a time, continuing from the last
row it showed (keyset paging). This index serves exactly that order, so a busy lab's
millionth entry is as quick to page to as its first. It is created on the partitioned
parent, so every monthly partition (and future ones) gets it.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE INDEX audit_log_lab_at_idx ON audit_log (lab_id, at DESC, id DESC)")


def downgrade() -> None:
    op.execute("DROP INDEX audit_log_lab_at_idx")
