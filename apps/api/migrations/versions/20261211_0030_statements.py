"""Lab statements (decision 060).

Revision ID: 0030
Revises: 0029
Created: 2026-12-11

A statement is the Manager's record of what the lab did in a period: for audits, and
when the law asks. It is made by the worker (a big lab's month is thousands of rows)
and kept with who asked for it and when. Its PDF is stored like a report's, with its
fingerprint. Patient lines appear only in a "detailed" statement.

Critical alerts get an index on when they were raised, for the statement's counts.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TYPE statement_kind AS ENUM ('summary', 'detailed');
    CREATE TYPE statement_status AS ENUM ('pending', 'ready', 'failed');

    CREATE TABLE statements (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      kind statement_kind NOT NULL,
      period_from date NOT NULL,
      period_to date NOT NULL,
      sections lab_section[] NOT NULL CHECK (cardinality(sections) BETWEEN 1 AND 3),
      status statement_status NOT NULL DEFAULT 'pending',
      data jsonb CHECK (data IS NULL OR jsonb_typeof(data) = 'object'),
      pdf_key text,
      pdf_sha256 text CHECK (pdf_sha256 IS NULL OR pdf_sha256 ~ '^[0-9a-f]{64}$'),
      requested_by uuid NOT NULL,
      requested_at timestamptz NOT NULL DEFAULT now(),
      ready_at timestamptz,
      CONSTRAINT statements_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT statements_period CHECK (period_from <= period_to
        AND period_to - period_from <= 366),
      CONSTRAINT statements_ready_has_data CHECK (
        status <> 'ready' OR (data IS NOT NULL AND pdf_key IS NOT NULL AND ready_at IS NOT NULL)),
      CONSTRAINT statements_lab_id_requested_by_fkey FOREIGN KEY (lab_id, requested_by)
        REFERENCES users (lab_id, id)
    );
    CREATE INDEX statements_recent_idx ON statements (lab_id, requested_at DESC);
    ALTER TABLE statements ENABLE ROW LEVEL SECURITY;
    ALTER TABLE statements FORCE ROW LEVEL SECURITY;
    CREATE POLICY statements_tenant ON statements FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    GRANT SELECT, INSERT, UPDATE (status, data, pdf_key, pdf_sha256, ready_at)
      ON statements TO aliquot_app;

    CREATE INDEX critical_alerts_raised_idx ON critical_alerts (lab_id, raised_at);
    """)


def downgrade() -> None:
    op.execute("""
    DROP INDEX critical_alerts_raised_idx;
    DROP TABLE statements;
    DROP TYPE statement_status;
    DROP TYPE statement_kind;
    """)
