"""Sign-in rate limits, database side (decision 026).

Revision ID: 0006
Revises: 0005
Created: 2026-12-01

Redis normally counts failed sign-ins. When it can't be reached, the API counts the
`auth.sign_in_failed` entries the audit log already holds, for this lab, IP and the
last 10 minutes. This partial index keeps that a small range scan: only failed
sign-ins are in it, ordered by IP and time. On a partitioned table it is created on
every monthly partition, including ones made later.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE INDEX audit_log_sign_in_failed_idx ON audit_log (lab_id, ip, at)
      WHERE action = 'auth.sign_in_failed';
    """)


def downgrade() -> None:
    op.execute("DROP INDEX audit_log_sign_in_failed_idx;")
