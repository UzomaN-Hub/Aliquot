"""Test catalogue: specimen types, tests, parameters, reference ranges (decision 028).

Revision ID: 0008
Revises: 0007
Created: 2026-12-02

Each lab owns its copy of the catalogue (SCHEMA.md §3), copied from Aliquot's defaults
when the Manager asks. Every table: lab_id, composite tenant-safe foreign keys, RLS
enabled and forced, the one tenant policy.

Clinical safety in the schema itself:
- A test can only be in a section the lab has (FK to lab_sections).
- Prices are integer kobo, never negative; a missing price means "not set yet".
- Calculated parameters name a known formula; anything else is refused.
- Ranges are sane (low <= high, critical limits outside the normal range) and are
  never deleted: a changed range is retired, so the lab's history of ranges stays.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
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
    CREATE TYPE parameter_value_type AS ENUM ('numeric', 'text', 'choice');
    CREATE TYPE range_sex AS ENUM ('M', 'F', 'any');

    CREATE TABLE specimen_types (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      code text NOT NULL CHECK (code ~ '^[A-Z0-9_]{1,20}$'),
      name text NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
      container text NOT NULL CHECK (length(container) BETWEEN 1 AND 100),
      created_at timestamptz NOT NULL DEFAULT now(),
      CONSTRAINT specimen_types_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT specimen_types_lab_id_code_key UNIQUE (lab_id, code)
    );
    """
        + _tenant("specimen_types", "SELECT, INSERT, UPDATE")
        + """
    CREATE TABLE tests (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      section lab_section NOT NULL,
      code text NOT NULL CHECK (code ~ '^[A-Z0-9_]{1,20}$'),
      name text NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
      specimen_type_id uuid NOT NULL,
      price_kobo bigint CHECK (price_kobo >= 0),
      tat_minutes integer NOT NULL CHECK (tat_minutes BETWEEN 1 AND 43200),
      active boolean NOT NULL DEFAULT true,
      sort integer NOT NULL DEFAULT 0,
      created_at timestamptz NOT NULL DEFAULT now(),
      updated_at timestamptz NOT NULL DEFAULT now(),
      updated_by uuid,
      CONSTRAINT tests_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT tests_lab_id_code_key UNIQUE (lab_id, code),
      CONSTRAINT tests_lab_id_section_fkey FOREIGN KEY (lab_id, section)
        REFERENCES lab_sections (lab_id, section),
      CONSTRAINT tests_lab_id_specimen_type_id_fkey FOREIGN KEY (lab_id, specimen_type_id)
        REFERENCES specimen_types (lab_id, id),
      CONSTRAINT tests_lab_id_updated_by_fkey FOREIGN KEY (lab_id, updated_by)
        REFERENCES users (lab_id, id)
    );
    -- The catalogue page lists a lab's tests by section.
    CREATE INDEX tests_section_idx ON tests (lab_id, section, sort, name);
    CREATE TRIGGER tests_updated_at BEFORE UPDATE ON tests
      FOR EACH ROW EXECUTE FUNCTION set_updated_at();
    """
        + _tenant("tests", "SELECT, INSERT, UPDATE")
        + """
    CREATE TABLE parameters (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      test_id uuid NOT NULL,
      code text NOT NULL CHECK (code ~ '^[A-Z0-9_]{1,20}$'),
      name text NOT NULL CHECK (length(name) BETWEEN 1 AND 200),
      unit text CHECK (length(unit) BETWEEN 1 AND 30),
      decimals smallint NOT NULL DEFAULT 0 CHECK (decimals BETWEEN 0 AND 4),
      value_type parameter_value_type NOT NULL DEFAULT 'numeric',
      choices jsonb,
      -- Calculated values use a named, tested formula, never free text (SCOPE.md).
      formula text CHECK (formula IN ('anion_gap', 'egfr_ckd_epi_2021', 'ldl_friedewald')),
      sort integer NOT NULL DEFAULT 0,
      CONSTRAINT parameters_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT parameters_test_code_key UNIQUE (lab_id, test_id, code),
      CONSTRAINT parameters_lab_id_test_id_fkey FOREIGN KEY (lab_id, test_id)
        REFERENCES tests (lab_id, id),
      CONSTRAINT parameters_formula_is_numeric CHECK (formula IS NULL OR value_type = 'numeric')
    );
    """
        + _tenant("parameters", "SELECT, INSERT, UPDATE")
        + """
    CREATE TABLE reference_ranges (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      parameter_id uuid NOT NULL,
      sex range_sex NOT NULL DEFAULT 'any',
      age_min_days integer NOT NULL DEFAULT 0 CHECK (age_min_days >= 0),
      age_max_days integer CHECK (age_max_days > age_min_days),
      low numeric(12, 4),
      high numeric(12, 4),
      critical_low numeric(12, 4),
      critical_high numeric(12, 4),
      created_at timestamptz NOT NULL DEFAULT now(),
      created_by uuid,
      retired_at timestamptz,
      retired_by uuid,
      CONSTRAINT reference_ranges_lab_id_parameter_id_fkey FOREIGN KEY (lab_id, parameter_id)
        REFERENCES parameters (lab_id, id),
      CONSTRAINT reference_ranges_lab_id_created_by_fkey FOREIGN KEY (lab_id, created_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT reference_ranges_lab_id_retired_by_fkey FOREIGN KEY (lab_id, retired_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT reference_ranges_has_a_limit CHECK (
        coalesce(low, high, critical_low, critical_high) IS NOT NULL),
      CONSTRAINT reference_ranges_low_le_high CHECK (low IS NULL OR high IS NULL OR low <= high),
      CONSTRAINT reference_ranges_critical_low_below CHECK (
        critical_low IS NULL OR low IS NULL OR critical_low < low),
      CONSTRAINT reference_ranges_critical_high_above CHECK (
        critical_high IS NULL OR high IS NULL OR critical_high > high),
      CONSTRAINT reference_ranges_critical_order CHECK (
        critical_low IS NULL OR critical_high IS NULL OR critical_low < critical_high)
    );
    -- Result entry and the editor read a parameter's current ranges.
    CREATE INDEX reference_ranges_current_idx ON reference_ranges (lab_id, parameter_id)
      WHERE retired_at IS NULL;
    """
        + _tenant("reference_ranges", "SELECT, INSERT, UPDATE")
        + """
    -- No DELETE on any catalogue table: tests are switched off, ranges are retired.
    """
    )


def downgrade() -> None:
    op.execute("""
    DROP TABLE reference_ranges;
    DROP TABLE parameters;
    DROP TABLE tests;
    DROP TABLE specimen_types;
    DROP TYPE range_sex;
    DROP TYPE parameter_value_type;
    """)
