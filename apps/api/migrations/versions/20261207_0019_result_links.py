"""Secure result links for patients (FLOWS §7, decision 043).

Revision ID: 0019
Revises: 0018
Created: 2026-12-07

- result_links: one row per link made for a released sample. Only the SHA-256 of the
  token is stored; the token itself exists once, in the link sent to the patient.
- A link ends three ways: it expires (48 h by default, a lab setting), a newer link
  for the same sample replaces it (revoked_at), or 5 wrong phone-digit tries lock it
  for 30 minutes (locked_until).
- Before the patient has proved anything, nobody knows which lab the link belongs to.
  One definer function, `result_link_lab`, turns a token hash into its lab id and
  nothing else; everything after that runs inside that lab's transaction, under RLS.
- Audit entries made by a link (opening, wrong digits) have actor type `patient_link`.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE audit_actor ADD VALUE IF NOT EXISTS 'patient_link'")

    op.execute("""
    CREATE TYPE link_audience AS ENUM ('patient', 'doctor');

    CREATE TABLE result_links (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      sample_id uuid NOT NULL,
      audience link_audience NOT NULL,
      token_hash text NOT NULL CHECK (token_hash ~ '^[0-9a-f]{64}$'),
      expires_at timestamptz NOT NULL,
      failed_attempts integer NOT NULL DEFAULT 0 CHECK (failed_attempts >= 0),
      locked_until timestamptz,
      first_opened_at timestamptz,
      last_opened_at timestamptz,
      revoked_at timestamptz,
      created_by uuid,
      created_at timestamptz NOT NULL DEFAULT now(),
      CONSTRAINT result_links_token_hash_key UNIQUE (token_hash),
      CONSTRAINT result_links_lab_id_sample_id_fkey FOREIGN KEY (lab_id, sample_id)
        REFERENCES samples (lab_id, id),
      CONSTRAINT result_links_lab_id_created_by_fkey FOREIGN KEY (lab_id, created_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT result_links_expires_after_created CHECK (expires_at > created_at)
    );
    -- The sample's live links, to replace them when a new one is made.
    CREATE INDEX result_links_live_idx ON result_links (lab_id, sample_id, audience)
      WHERE revoked_at IS NULL;

    ALTER TABLE result_links ENABLE ROW LEVEL SECURITY;
    ALTER TABLE result_links FORCE ROW LEVEL SECURITY;
    CREATE POLICY result_links_tenant ON result_links FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    GRANT SELECT, INSERT ON result_links TO aliquot_app;
    GRANT UPDATE (failed_attempts, locked_until, first_opened_at, last_opened_at, revoked_at)
      ON result_links TO aliquot_app;

    -- Token hash to lab, and nothing else, for the public page.
    CREATE POLICY result_links_lookup ON result_links FOR SELECT TO aliquot_lookup
      USING (true);
    GRANT SELECT (token_hash, lab_id) ON result_links TO aliquot_lookup;
    CREATE FUNCTION result_link_lab(p_token_hash text)
      RETURNS uuid
      LANGUAGE sql STABLE SECURITY DEFINER
      SET search_path = public, pg_temp
      AS $$ SELECT lab_id FROM result_links WHERE token_hash = p_token_hash $$;
    GRANT CREATE ON SCHEMA public TO aliquot_lookup;
    ALTER FUNCTION result_link_lab(text) OWNER TO aliquot_lookup;
    REVOKE CREATE ON SCHEMA public FROM aliquot_lookup;
    REVOKE ALL ON FUNCTION result_link_lab(text) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION result_link_lab(text) TO aliquot_app;
    """)


def downgrade() -> None:
    # The audit_actor value stays: Postgres can't drop an enum value, and old audit
    # rows may use it.
    op.execute("""
    DROP FUNCTION result_link_lab(text);
    DROP TABLE result_links;
    DROP TYPE link_audience;
    """)
