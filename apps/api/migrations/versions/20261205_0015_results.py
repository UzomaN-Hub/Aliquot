"""Results for chemical pathology (and haematology later): versioned, never overwritten
(decision 037).

Revision ID: 0015
Revises: 0014
Created: 2026-12-05

- test_runs: one per test on a sample. Its status follows the work: pending →
  entered (all values in) → verified → released (Stage 8).
- results: one row per parameter per VERSION. Saving again adds a version; the
  old row stays, marked not current. The app may change only that marker: the
  column-level grant allows UPDATE of is_current and nothing else, so a stored value,
  unit, range or flag can never be edited, by a bug or by hand-written SQL.
- What the patient's result was judged against is copied in: unit, reference and
  critical limits, and a note when no range applied (e.g. a child with adult-only
  ranges). Editing the catalogue later never changes history.
- At most one current row per parameter (partial unique index).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tenant(table: str) -> str:
    return f"""
    ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
    ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
    CREATE POLICY {table}_tenant ON {table} FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    """


def upgrade() -> None:
    op.execute(
        """
    CREATE TYPE test_run_status AS ENUM ('pending', 'entered', 'verified', 'released', 'amended');
    CREATE TYPE result_flag AS ENUM ('N', 'H', 'L', 'CH', 'CL', 'ABN');

    CREATE TABLE test_runs (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      sample_id uuid NOT NULL,
      test_id uuid NOT NULL,
      status test_run_status NOT NULL DEFAULT 'pending',
      current_version integer NOT NULL DEFAULT 0 CHECK (current_version >= 0),
      entered_at timestamptz,
      entered_by uuid,
      created_at timestamptz NOT NULL DEFAULT now(),
      CONSTRAINT test_runs_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT test_runs_one_per_test UNIQUE (lab_id, sample_id, test_id),
      CONSTRAINT test_runs_lab_id_sample_id_fkey FOREIGN KEY (lab_id, sample_id)
        REFERENCES samples (lab_id, id),
      CONSTRAINT test_runs_lab_id_test_id_fkey FOREIGN KEY (lab_id, test_id)
        REFERENCES tests (lab_id, id),
      CONSTRAINT test_runs_lab_id_entered_by_fkey FOREIGN KEY (lab_id, entered_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT test_runs_entered_has_who CHECK ((entered_at IS NULL) = (entered_by IS NULL))
    );
    CREATE INDEX test_runs_verification_idx ON test_runs (lab_id, status)
      WHERE status = 'entered';
    """
        + _tenant("test_runs")
        + """
    GRANT SELECT, INSERT, UPDATE ON test_runs TO aliquot_app;

    CREATE TABLE results (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      test_run_id uuid NOT NULL,
      parameter_id uuid NOT NULL,
      version integer NOT NULL CHECK (version >= 1),
      parameter_code text NOT NULL,
      parameter_name text NOT NULL,
      value_numeric numeric(14, 4),
      value_text text CHECK (length(value_text) <= 500),
      unit text,
      ref_low numeric(12, 4),
      ref_high numeric(12, 4),
      crit_low numeric(12, 4),
      crit_high numeric(12, 4),
      range_note text,
      flag result_flag,
      is_calculated boolean NOT NULL DEFAULT false,
      is_current boolean NOT NULL DEFAULT true,
      entered_by uuid NOT NULL,
      entered_at timestamptz NOT NULL DEFAULT now(),
      amend_reason text CHECK (length(amend_reason) <= 500),
      CONSTRAINT results_lab_id_test_run_id_fkey FOREIGN KEY (lab_id, test_run_id)
        REFERENCES test_runs (lab_id, id),
      CONSTRAINT results_lab_id_parameter_id_fkey FOREIGN KEY (lab_id, parameter_id)
        REFERENCES parameters (lab_id, id),
      CONSTRAINT results_lab_id_entered_by_fkey FOREIGN KEY (lab_id, entered_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT results_one_version UNIQUE (lab_id, test_run_id, parameter_id, version),
      CONSTRAINT results_has_a_value CHECK (value_numeric IS NOT NULL OR value_text IS NOT NULL)
    );
    CREATE UNIQUE INDEX results_current_idx ON results (test_run_id, parameter_id)
      WHERE is_current;
    """
        + _tenant("results")
        + """
    -- Values are never edited: only the "current" marker may change.
    GRANT SELECT, INSERT ON results TO aliquot_app;
    GRANT UPDATE (is_current) ON results TO aliquot_app;
    """
    )


def downgrade() -> None:
    op.execute("""
    DROP TABLE results;
    DROP TABLE test_runs;
    DROP TYPE result_flag;
    DROP TYPE test_run_status;
    """)
