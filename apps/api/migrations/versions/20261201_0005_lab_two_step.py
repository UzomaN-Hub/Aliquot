"""Two-step sign-in for lab staff (decision 024).

Revision ID: 0005
Revises: 0004
Created: 2026-12-01

`users` already holds the encrypted TOTP secret (0001). This adds what the console
learned it needs: the last time step used (no replays) and the 5-try lock. Recovery
codes get their own lab-owned table, built like the console's (0004) but tenant-safe:
lab_id, a composite FK to users, RLS enabled and forced, the one tenant policy.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    ALTER TABLE users
      ADD COLUMN totp_last_step bigint,
      ADD COLUMN totp_failed_attempts integer NOT NULL DEFAULT 0,
      ADD COLUMN totp_locked_until timestamptz;

    CREATE TABLE recovery_codes (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      user_id uuid NOT NULL,
      code_hash text NOT NULL UNIQUE,
      created_at timestamptz NOT NULL DEFAULT now(),
      used_at timestamptz,
      revoked_at timestamptz,
      CONSTRAINT recovery_codes_lab_id_user_id_fkey FOREIGN KEY (lab_id, user_id)
        REFERENCES users (lab_id, id)
    );
    -- "How many are left" and "cancel the old set" both read one person's usable codes.
    CREATE INDEX recovery_codes_usable_idx ON recovery_codes (lab_id, user_id)
      WHERE used_at IS NULL AND revoked_at IS NULL;

    ALTER TABLE recovery_codes ENABLE ROW LEVEL SECURITY;
    ALTER TABLE recovery_codes FORCE ROW LEVEL SECURITY;
    CREATE POLICY recovery_codes_tenant ON recovery_codes FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    -- No DELETE: used and cancelled codes stay as a record.
    GRANT SELECT, INSERT, UPDATE ON recovery_codes TO aliquot_app;
    """)


def downgrade() -> None:
    op.execute("""
    DROP TABLE recovery_codes;
    ALTER TABLE users
      DROP COLUMN totp_locked_until,
      DROP COLUMN totp_failed_attempts,
      DROP COLUMN totp_last_step;
    """)
