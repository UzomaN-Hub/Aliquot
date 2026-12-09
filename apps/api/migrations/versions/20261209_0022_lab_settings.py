"""The Manager edits their own lab's details and settings (PAGES 32, decision 046).

Revision ID: 0022
Revises: 0021
Created: 2026-12-09

Until now only the platform console could change a lab; the lab app could read its
own row and nothing more. The Manager now updates a short list of columns on their
own lab only: the contact details printed on reports, the logo, and `settings`
(signatories, link expiry, alert timing). The name, address (slug), status and
timezone stay with the console.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE POLICY labs_own_update ON labs FOR UPDATE TO aliquot_app
      USING (id = app_current_lab_id()) WITH CHECK (id = app_current_lab_id());
    GRANT UPDATE (legal_name, address, phone, email, logo_key, settings, updated_at)
      ON labs TO aliquot_app;
    """)


def downgrade() -> None:
    op.execute("""
    REVOKE UPDATE (legal_name, address, phone, email, logo_key, settings, updated_at)
      ON labs FROM aliquot_app;
    DROP POLICY labs_own_update ON labs;
    """)
