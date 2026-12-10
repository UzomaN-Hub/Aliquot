"""Home for the bench and the Manager (PAGES 9, decision 054).

Revision ID: 0025
Revises: 0024
Created: 2026-12-11

The Manager's Home counts today's samples by what happened to them (received,
released, rejected) and today's money taken. Sample events are the record of what
happened when, so one index on (lab, status, time) answers every "how many reached
this status since 08:00?". It also covers the "released in the last 3 days" list,
so the narrower index from 0024 goes. Requests get an index on when they were paid.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0025"
down_revision: str | None = "0024"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE INDEX sample_events_status_at_idx ON sample_events (lab_id, to_status, at);
    DROP INDEX sample_events_released_idx;
    CREATE INDEX requests_paid_at_idx ON requests (lab_id, paid_at) WHERE paid_at IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX requests_paid_at_idx;
    CREATE INDEX sample_events_released_idx
      ON sample_events (lab_id, at DESC) WHERE to_status = 'released';
    DROP INDEX sample_events_status_at_idx;
    """)
