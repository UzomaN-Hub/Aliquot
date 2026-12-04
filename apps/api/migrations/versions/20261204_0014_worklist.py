"""Section worklist: STAT copied onto each sample, and an index in worklist order
(decision 036).

Revision ID: 0014
Revises: 0013
Created: 2026-12-04

- is_stat: the request's priority, copied when the container is made (like prices and
  specimens), so the worklist sorts within samples alone.
- The partial index holds only samples on a bench (received or in progress), already
  in worklist order: STAT first, then the earliest due. Reading a section's worklist
  is then a short walk down the index, with no sort, however many samples the lab
  has ever had.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE samples ADD COLUMN is_stat boolean NOT NULL DEFAULT false;
    UPDATE samples s SET is_stat = true
      FROM requests r
     WHERE r.lab_id = s.lab_id AND r.id = s.request_id AND r.priority = 'stat';
    CREATE INDEX samples_worklist_idx
      ON samples (lab_id, section, is_stat DESC, due_at)
      WHERE status IN ('received', 'in_progress');
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX samples_worklist_idx;
    ALTER TABLE samples DROP COLUMN is_stat;
    """)
