"""Microbiology work, saved as versions (decision 057).

Revision ID: 0028
Revises: 0027
Created: 2026-12-11

A culture is recorded over days: macroscopy and microscopy on day one, the plates
read the next morning, organisms and sensitivities after that. Each save keeps the
whole worksheet as a new version; no version is ever changed. The app role may only
INSERT and SELECT `micro_versions` (no UPDATE, no DELETE), so the database itself
keeps the history, as it does for chemistry results (decision 037).

`micro_reports` holds one row per test per sample: where the work stands and which
version is current. Only those bookkeeping columns can be updated.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0028"
down_revision: str | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tenant(table: str, grants: str) -> str:
    return f"""
    ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
    ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
    CREATE POLICY {table}_tenant ON {table} FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    GRANT {grants} ON {table} TO aliquot_app;
    """


def upgrade() -> None:
    op.execute(
        """
    CREATE TYPE micro_status AS ENUM ('in_progress', 'preliminary', 'final', 'amended');
    CREATE TYPE micro_stage AS ENUM ('microscopy', 'culture', 'identification', 'sensitivity');

    CREATE TABLE micro_reports (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      sample_id uuid NOT NULL,
      test_id uuid NOT NULL,
      status micro_status NOT NULL DEFAULT 'in_progress',
      stage micro_stage NOT NULL DEFAULT 'microscopy',
      current_version integer NOT NULL DEFAULT 0 CHECK (current_version >= 0),
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      CONSTRAINT micro_reports_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT micro_reports_one_per_test UNIQUE (lab_id, sample_id, test_id),
      CONSTRAINT micro_reports_lab_id_sample_id_fkey FOREIGN KEY (lab_id, sample_id)
        REFERENCES samples (lab_id, id),
      CONSTRAINT micro_reports_lab_id_test_id_fkey FOREIGN KEY (lab_id, test_id)
        REFERENCES tests (lab_id, id)
    );
    """
        + _tenant(
            "micro_reports",
            "SELECT, INSERT, UPDATE (status, stage, current_version, updated_at)",
        )
        + """
    CREATE TABLE micro_versions (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      report_id uuid NOT NULL,
      version integer NOT NULL CHECK (version >= 1),
      stage micro_stage NOT NULL,
      work jsonb NOT NULL CHECK (jsonb_typeof(work) = 'object'),
      entered_by uuid NOT NULL,
      entered_at timestamptz NOT NULL DEFAULT now(),
      reason text CHECK (length(reason) BETWEEN 3 AND 500),
      CONSTRAINT micro_versions_one_number UNIQUE (lab_id, report_id, version),
      CONSTRAINT micro_versions_lab_id_report_id_fkey FOREIGN KEY (lab_id, report_id)
        REFERENCES micro_reports (lab_id, id),
      CONSTRAINT micro_versions_lab_id_entered_by_fkey FOREIGN KEY (lab_id, entered_by)
        REFERENCES users (lab_id, id)
    );
    """
        + _tenant("micro_versions", "SELECT, INSERT")
    )


def downgrade() -> None:
    op.execute("""
    DROP TABLE micro_versions;
    DROP TABLE micro_reports;
    DROP TYPE micro_stage;
    DROP TYPE micro_status;
    """)
