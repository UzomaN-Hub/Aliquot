"""A public landing page for every lab (decision 055).

Revision ID: 0026
Revises: 0025
Created: 2026-12-11

The landing page is public: anyone with the lab's address sees it, before sign-in.
Like the sign-in page's branding (`public_lab_by_slug`, 0001), it reads the lab through
a SECURITY DEFINER function that returns only what is meant to be public: the name,
status, logo, the lab's own contact details and the landing content the Manager wrote
(labs.settings -> 'landing'). Nothing else in `labs` (settings like signatories or
timings, ids of other records) leaves the database this way.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE FUNCTION public_lab_landing(p_slug text)
      RETURNS TABLE (name text, slug text, status lab_status, logo_key text,
                     address text, phone text, email text, landing jsonb)
      LANGUAGE sql STABLE SECURITY DEFINER
      SET search_path = public, pg_temp
      AS $$ SELECT name, slug, status, logo_key, address, phone, email,
                   coalesce(settings -> 'landing', '{}'::jsonb)
              FROM labs WHERE slug = p_slug $$;
    GRANT CREATE ON SCHEMA public TO aliquot_lookup;
    ALTER FUNCTION public_lab_landing(text) OWNER TO aliquot_lookup;
    REVOKE CREATE ON SCHEMA public FROM aliquot_lookup;
    REVOKE ALL ON FUNCTION public_lab_landing(text) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION public_lab_landing(text) TO aliquot_app;
    """)


def downgrade() -> None:
    op.execute("DROP FUNCTION public_lab_landing(text);")
