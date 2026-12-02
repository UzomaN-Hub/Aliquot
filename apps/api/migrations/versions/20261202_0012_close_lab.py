"""Close a lab: a permanent archive, separate from a temporary suspension (decision 034).

Revision ID: 0012
Revises: 0011
Created: 2026-12-02

- lab_status gains 'closed'. A closed lab's staff can't sign in (like suspended),
  its data is kept untouched, and the console treats it as read-only.
- closed_at is set exactly when a lab is closed (CHECK).
- The address (slug) stays on the row, so it is never given to another lab: old
  patient links and printed reports carry it.

Postgres can't take a value back out of an enum, so the downgrade keeps 'closed'
in the type (unused) and turns any closed lab into a suspended one.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # A new enum value must be committed before anything can use it (the CHECK below).
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE lab_status ADD VALUE IF NOT EXISTS 'closed'")
    op.execute("""
    ALTER TABLE labs ADD COLUMN closed_at timestamptz;
    ALTER TABLE labs ADD CONSTRAINT labs_closed_has_date
      CHECK ((status = 'closed') = (closed_at IS NOT NULL));
    """)


def downgrade() -> None:
    op.execute("""
    UPDATE labs SET status = 'suspended', suspended_at = closed_at WHERE status = 'closed';
    ALTER TABLE labs DROP CONSTRAINT labs_closed_has_date;
    ALTER TABLE labs DROP COLUMN closed_at;
    """)
