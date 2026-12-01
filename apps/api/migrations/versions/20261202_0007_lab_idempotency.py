"""Idempotency keys for lab writes (decision 027).

Revision ID: 0007
Revises: 0006
Created: 2026-12-02

A finished lab write keeps its answer under (lab, person, key) so a retried request
(a double click, a dropped connection) gets the same answer instead of doing the
work twice. Lab-owned: lab_id, composite FK to users, RLS enabled and forced. Rows
are only ever added (a cleanup job for old keys arrives with Celery Beat).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE idempotency_keys (
      lab_id uuid NOT NULL REFERENCES labs (id),
      user_id uuid NOT NULL,
      key text NOT NULL CHECK (length(key) BETWEEN 8 AND 200),
      request_hash text NOT NULL,
      response_status integer NOT NULL,
      response_body jsonb NOT NULL,
      created_at timestamptz NOT NULL DEFAULT now(),
      PRIMARY KEY (lab_id, user_id, key),
      CONSTRAINT idempotency_keys_lab_id_user_id_fkey FOREIGN KEY (lab_id, user_id)
        REFERENCES users (lab_id, id)
    );
    -- For the later cleanup job (delete keys older than a day).
    CREATE INDEX idempotency_keys_created_idx ON idempotency_keys (created_at);

    ALTER TABLE idempotency_keys ENABLE ROW LEVEL SECURITY;
    ALTER TABLE idempotency_keys FORCE ROW LEVEL SECURITY;
    CREATE POLICY idempotency_keys_tenant ON idempotency_keys FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    GRANT SELECT, INSERT ON idempotency_keys TO aliquot_app;
    """)


def downgrade() -> None:
    op.execute("DROP TABLE idempotency_keys;")
