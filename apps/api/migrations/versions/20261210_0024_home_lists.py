"""Home page lists for Front Desk (PAGES 9, decision 053).

Revision ID: 0024
Revises: 0023
Created: 2026-12-10

Three short lists, read every time Front Desk opens Home: results ready to give out
(released in the last few days), samples waiting to be collected, requests waiting
for payment. Each is a small slice of a large table, so each gets a partial index
that holds only that slice: the index stays tiny however many samples a lab has.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE INDEX sample_events_released_idx
      ON sample_events (lab_id, at DESC) WHERE to_status = 'released';
    CREATE INDEX samples_awaiting_collection_idx
      ON samples (lab_id, created_at) WHERE status = 'awaiting_collection';
    CREATE INDEX requests_awaiting_payment_idx
      ON requests (lab_id, created_at) WHERE payment_status = 'awaiting';
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX requests_awaiting_payment_idx;
    DROP INDEX samples_awaiting_collection_idx;
    DROP INDEX sample_events_released_idx;
    """)
