"""Verify and release (decision 038).

Revision ID: 0016
Revises: 0015
Created: 2026-12-05

- test_runs record who verified and when, and when the result was released. The
  verifier is the accountable person (ROLES.md: Chief Scientists, own entries
  included). Who travels with when, checked by the database.
- A partial index holds exactly the samples waiting for verification, in queue
  order (STAT first, then the earliest due), like the worklist's (migration 0014).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE test_runs
      ADD COLUMN verified_at timestamptz,
      ADD COLUMN verified_by uuid,
      ADD COLUMN released_at timestamptz,
      ADD CONSTRAINT test_runs_lab_id_verified_by_fkey FOREIGN KEY (lab_id, verified_by)
        REFERENCES users (lab_id, id),
      ADD CONSTRAINT test_runs_verified_has_who
        CHECK ((verified_at IS NULL) = (verified_by IS NULL)),
      ADD CONSTRAINT test_runs_released_after_verified
        CHECK (released_at IS NULL OR verified_at IS NOT NULL);
    CREATE INDEX samples_verification_idx
      ON samples (lab_id, section, is_stat DESC, due_at)
      WHERE status = 'resulted';
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX samples_verification_idx;
    ALTER TABLE test_runs
      DROP CONSTRAINT test_runs_released_after_verified,
      DROP CONSTRAINT test_runs_verified_has_who,
      DROP CONSTRAINT test_runs_lab_id_verified_by_fkey,
      DROP COLUMN released_at,
      DROP COLUMN verified_by,
      DROP COLUMN verified_at;
    """)
