"""Sample collection and reception rules, kept by the database too (decision 035).

Revision ID: 0013
Revises: 0012
Created: 2026-12-02

- Who and when travel together: collected_at with collected_by, received_at with
  received_by, and a rejected sample always has who, when and a reason.
- Rejection reasons are a fixed list (FLOWS §4.1), plus "other" with a note.
- The service enforces the order of steps; these CHECKs make sure no bug or
  hand-written SQL can leave a sample half-recorded.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE samples
      ADD CONSTRAINT samples_collected_has_who
        CHECK ((collected_at IS NULL) = (collected_by IS NULL)),
      ADD CONSTRAINT samples_received_has_who
        CHECK ((received_at IS NULL) = (received_by IS NULL)),
      ADD CONSTRAINT samples_rejected_has_details
        CHECK (status <> 'rejected' OR (
          rejected_at IS NOT NULL AND rejected_by IS NOT NULL AND rejection_reason IS NOT NULL)),
      ADD CONSTRAINT samples_rejection_reason_known
        CHECK (rejection_reason IN (
          'haemolysed', 'clotted', 'insufficient', 'wrong_container', 'unlabelled', 'other'));
    """)


def downgrade() -> None:
    op.execute("""
    ALTER TABLE samples
      DROP CONSTRAINT samples_rejection_reason_known,
      DROP CONSTRAINT samples_rejected_has_details,
      DROP CONSTRAINT samples_received_has_who,
      DROP CONSTRAINT samples_collected_has_who;
    """)
