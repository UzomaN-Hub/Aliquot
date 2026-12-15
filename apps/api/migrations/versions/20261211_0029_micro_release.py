"""Microbiology reports: preliminary, final and amended (decision 059).

Revision ID: 0029
Revises: 0028
Created: 2026-12-11

A Chief Scientist may send a preliminary report while the culture is still growing
(e.g. the Gram stain on day one), and later verifies and releases the final one. Who did
each and when is kept on the report row; the work itself stays in its versions.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE micro_reports
      ADD COLUMN preliminary_at timestamptz,
      ADD COLUMN preliminary_by uuid,
      ADD COLUMN verified_at timestamptz,
      ADD COLUMN verified_by uuid,
      ADD COLUMN released_at timestamptz,
      ADD CONSTRAINT micro_reports_lab_id_preliminary_by_fkey FOREIGN KEY (lab_id, preliminary_by)
        REFERENCES users (lab_id, id),
      ADD CONSTRAINT micro_reports_lab_id_verified_by_fkey FOREIGN KEY (lab_id, verified_by)
        REFERENCES users (lab_id, id),
      ADD CONSTRAINT micro_reports_preliminary_has_who
        CHECK ((preliminary_at IS NULL) = (preliminary_by IS NULL)),
      ADD CONSTRAINT micro_reports_verified_has_who
        CHECK ((verified_at IS NULL) = (verified_by IS NULL)),
      ADD CONSTRAINT micro_reports_released_after_verified
        CHECK (released_at IS NULL OR verified_at IS NOT NULL);
    GRANT UPDATE (preliminary_at, preliminary_by, verified_at, verified_by, released_at)
      ON micro_reports TO aliquot_app;
    """)


def downgrade() -> None:
    op.execute("""
    REVOKE UPDATE (preliminary_at, preliminary_by, verified_at, verified_by, released_at)
      ON micro_reports FROM aliquot_app;
    ALTER TABLE micro_reports
      DROP CONSTRAINT micro_reports_released_after_verified,
      DROP CONSTRAINT micro_reports_verified_has_who,
      DROP CONSTRAINT micro_reports_preliminary_has_who,
      DROP CONSTRAINT micro_reports_lab_id_verified_by_fkey,
      DROP CONSTRAINT micro_reports_lab_id_preliminary_by_fkey,
      DROP COLUMN released_at,
      DROP COLUMN verified_by,
      DROP COLUMN verified_at,
      DROP COLUMN preliminary_by,
      DROP COLUMN preliminary_at;
    """)
