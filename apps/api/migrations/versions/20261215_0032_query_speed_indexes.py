"""Two indexes the million-sample check asked for (decision 064).

Revision ID: 0032
Revises: 0031
Created: 2026-12-15

Found by `perf_explain` on a lab with 50,000 samples; both were whole-table reads:
- The bench Home counts samples that are received, in progress or resulted. Each of the
  two existing partial indexes holds only some of those, so Postgres read the table.
  `samples_open_idx` holds exactly these samples, with the counted columns INCLUDEd,
  so the counts come from the index alone.
- Scanning a barcode asks "was this sample recollected?" by `recollection_of_id`, which
  had no index. `samples_recollection_idx` holds only samples that replace another.

Plain CREATE INDEX: before launch the tables are small. On a live database with large
tables this would be CREATE INDEX CONCURRENTLY, in a migration of its own.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE INDEX samples_open_idx ON samples (lab_id, section)
      INCLUDE (status, due_at, is_stat)
      WHERE status IN ('received', 'in_progress', 'resulted');
    CREATE INDEX samples_recollection_idx ON samples (lab_id, recollection_of_id)
      WHERE recollection_of_id IS NOT NULL;
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX samples_recollection_idx;
    DROP INDEX samples_open_idx;
    """)
