"""Microbiology lists: the lab's organisms, antibiotics and antibiotic panels (decision 056).

Revision ID: 0027
Revises: 0026
Created: 2026-12-11

Like reference ranges, these are the lab's own (SCOPE.md: "configurable organism and
antibiotic lists per lab"): defaults are copied in once as a starting point, then the
Manager adds, renames, retires and groups them. Nothing is deleted: a retired organism
may already be on a released report, so it is only switched off (`active`).

A panel is the set of antibiotics tested together against an isolate (e.g. "Urine,
Gram-negative"); the bench picks a panel and every antibiotic in it gets a line.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0027"
down_revision: str | None = "0026"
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
    CREATE TABLE organisms (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      name text NOT NULL CHECK (length(name) BETWEEN 2 AND 120),
      gram text NOT NULL CHECK (gram IN ('pos', 'neg', 'n/a')),
      active boolean NOT NULL DEFAULT true,
      created_at timestamptz NOT NULL DEFAULT now(),
      CONSTRAINT organisms_lab_id_id_key UNIQUE (lab_id, id)
    );
    CREATE UNIQUE INDEX organisms_lab_name_key ON organisms (lab_id, lower(name));
    """
        + _tenant("organisms", "SELECT, INSERT, UPDATE (name, gram, active)")
        + """
    CREATE TABLE antibiotics (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      name text NOT NULL CHECK (length(name) BETWEEN 2 AND 120),
      class text NOT NULL CHECK (length(class) BETWEEN 2 AND 80),
      active boolean NOT NULL DEFAULT true,
      created_at timestamptz NOT NULL DEFAULT now(),
      CONSTRAINT antibiotics_lab_id_id_key UNIQUE (lab_id, id)
    );
    CREATE UNIQUE INDEX antibiotics_lab_name_key ON antibiotics (lab_id, lower(name));
    """
        + _tenant("antibiotics", "SELECT, INSERT, UPDATE (name, class, active)")
        + """
    CREATE TABLE antibiotic_panels (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      name text NOT NULL CHECK (length(name) BETWEEN 2 AND 120),
      active boolean NOT NULL DEFAULT true,
      created_at timestamptz NOT NULL DEFAULT now(),
      CONSTRAINT antibiotic_panels_lab_id_id_key UNIQUE (lab_id, id)
    );
    CREATE UNIQUE INDEX antibiotic_panels_lab_name_key
      ON antibiotic_panels (lab_id, lower(name));
    """
        + _tenant("antibiotic_panels", "SELECT, INSERT, UPDATE (name, active)")
        + """
    -- Which antibiotics a panel holds, in the order the bench sees them. Replacing a
    -- panel's list deletes and re-adds rows here: membership is configuration, not a
    -- clinical record (the antibiotics on a report are copied onto the report).
    CREATE TABLE antibiotic_panel_items (
      lab_id uuid NOT NULL,
      panel_id uuid NOT NULL,
      antibiotic_id uuid NOT NULL,
      sort integer NOT NULL DEFAULT 0,
      PRIMARY KEY (lab_id, panel_id, antibiotic_id),
      CONSTRAINT antibiotic_panel_items_lab_id_panel_id_fkey FOREIGN KEY (lab_id, panel_id)
        REFERENCES antibiotic_panels (lab_id, id),
      CONSTRAINT antibiotic_panel_items_lab_id_antibiotic_id_fkey
        FOREIGN KEY (lab_id, antibiotic_id) REFERENCES antibiotics (lab_id, id)
    );
    """
        + _tenant("antibiotic_panel_items", "SELECT, INSERT, DELETE")
    )


def downgrade() -> None:
    op.execute("""
    DROP TABLE antibiotic_panel_items;
    DROP TABLE antibiotic_panels;
    DROP TABLE antibiotics;
    DROP TABLE organisms;
    """)
