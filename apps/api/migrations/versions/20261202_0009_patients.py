"""Patients: registration and fast, forgiving search (decision 029).

Revision ID: 0009
Revises: 0008
Created: 2026-12-02

Lab-owned (a person seen at two labs is two patients; labs never share records).
Search (ARCHITECTURE.md §3):
- names: a trigram GIN index, so "Eze", "Ezeh" and typos still match;
- phone and hospital number: B-tree, for exact or starts-with lookups.
Sex and date of birth are required: reference ranges depend on both. When only an
age is known, the birth date is estimated and marked so.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    -- Trigram matching for fuzzy name search. In the public schema, so the app role
    -- can use its functions and operators.
    CREATE EXTENSION IF NOT EXISTS pg_trgm WITH SCHEMA public;

    CREATE TYPE patient_sex AS ENUM ('M', 'F');

    CREATE TABLE patients (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      hospital_no text CHECK (length(hospital_no) BETWEEN 1 AND 40),
      surname text NOT NULL CHECK (length(surname) BETWEEN 1 AND 100),
      other_names text NOT NULL CHECK (length(other_names) BETWEEN 1 AND 200),
      sex patient_sex NOT NULL,
      date_of_birth date NOT NULL CHECK (date_of_birth > DATE '1900-01-01'),
      dob_estimated boolean NOT NULL DEFAULT false,
      -- Digits with country code, e.g. 2348031234567: one form, so search and
      -- duplicate checks match however it was typed.
      phone text CHECK (phone ~ '^[0-9]{8,15}$'),
      email text CHECK (email = lower(email) AND length(email) BETWEEN 3 AND 254),
      address text CHECK (length(address) <= 500),
      -- Lower-cased "surname other names", kept by the database itself, for search.
      search_name text GENERATED ALWAYS AS (lower(surname || ' ' || other_names)) STORED,
      merged_into_id uuid,
      created_at timestamptz NOT NULL DEFAULT now(),
      created_by uuid NOT NULL,
      updated_at timestamptz NOT NULL DEFAULT now(),
      updated_by uuid,
      CONSTRAINT patients_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT patients_lab_id_created_by_fkey FOREIGN KEY (lab_id, created_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT patients_lab_id_updated_by_fkey FOREIGN KEY (lab_id, updated_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT patients_lab_id_merged_into_id_fkey FOREIGN KEY (lab_id, merged_into_id)
        REFERENCES patients (lab_id, id)
    );
    CREATE TRIGGER patients_updated_at BEFORE UPDATE ON patients
      FOR EACH ROW EXECUTE FUNCTION set_updated_at();

    -- A hospital number belongs to one patient per lab (when the lab uses them).
    CREATE UNIQUE INDEX patients_hospital_no_key ON patients (lab_id, hospital_no)
      WHERE hospital_no IS NOT NULL;
    -- Fuzzy name search; lab_id is applied by RLS on top.
    CREATE INDEX patients_search_name_trgm_idx ON patients
      USING gin (search_name gin_trgm_ops);
    -- Phone: exact and starts-with lookups, and the duplicate check.
    CREATE INDEX patients_phone_idx ON patients (lab_id, phone text_pattern_ops)
      WHERE phone IS NOT NULL;
    -- Duplicate check: same name and birth date.
    CREATE INDEX patients_name_dob_idx ON patients (lab_id, search_name, date_of_birth);

    ALTER TABLE patients ENABLE ROW LEVEL SECURITY;
    ALTER TABLE patients FORCE ROW LEVEL SECURITY;
    CREATE POLICY patients_tenant ON patients FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    -- No DELETE: patients are never removed (duplicates are merged later).
    GRANT SELECT, INSERT, UPDATE ON patients TO aliquot_app;
    """)


def downgrade() -> None:
    # The extension stays: other databases on the server may use it.
    op.execute("""
    DROP TABLE patients;
    DROP TYPE patient_sex;
    """)
