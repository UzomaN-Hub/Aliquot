"""The outbox: side effects (PDFs, messages) recorded in the same transaction as the
change that causes them, then carried out by the worker (decision 040).

Revision ID: 0017
Revises: 0016
Created: 2026-12-06

- outbox: one row per event, e.g. `results.released` for a sample. The payload holds
  ids only, never names, phone numbers or values. A change that rolls back leaves no
  event, so nothing is ever sent for something that didn't happen.
- The app may mark an event done, failed or due again; it can't edit what the event
  says (column-level grants) and can't delete it.
- `available_at` is when the event may next be picked up: now when written, later
  while a worker holds it (a lease) or after a failure (backoff).
- The worker has no lab of its own, so finding due events across labs goes through
  one narrow definer function, `outbox_claim_due`: it returns ids, labs and event
  types only. Each event is then handled inside its own lab's transaction, under RLS.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    CREATE TABLE outbox (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      event_type text NOT NULL CHECK (event_type ~ '^[a-z_]+\\.[a-z_]+$'),
      payload jsonb NOT NULL DEFAULT '{}'::jsonb,
      created_at timestamptz NOT NULL DEFAULT now(),
      available_at timestamptz NOT NULL DEFAULT now(),
      attempts integer NOT NULL DEFAULT 0 CHECK (attempts >= 0),
      processed_at timestamptz,
      failed_at timestamptz,
      last_error text CHECK (length(last_error) <= 300),
      CONSTRAINT outbox_one_ending CHECK (processed_at IS NULL OR failed_at IS NULL)
    );
    -- Worker pickup: only events still waiting, oldest due first.
    CREATE INDEX outbox_due_idx ON outbox (available_at)
      WHERE processed_at IS NULL AND failed_at IS NULL;
    CREATE INDEX outbox_lab_idx ON outbox (lab_id, created_at);

    ALTER TABLE outbox ENABLE ROW LEVEL SECURITY;
    ALTER TABLE outbox FORCE ROW LEVEL SECURITY;
    CREATE POLICY outbox_tenant ON outbox FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    GRANT SELECT, INSERT ON outbox TO aliquot_app;
    GRANT UPDATE (available_at, attempts, processed_at, failed_at, last_error)
      ON outbox TO aliquot_app;

    -- Finding due events across labs: the lease column only, through one function.
    CREATE POLICY outbox_lookup ON outbox FOR ALL TO aliquot_lookup
      USING (true) WITH CHECK (true);
    GRANT SELECT, UPDATE (available_at) ON outbox TO aliquot_lookup;
    CREATE FUNCTION outbox_claim_due(p_limit integer, p_lease_seconds integer)
      RETURNS TABLE (id uuid, lab_id uuid, event_type text)
      LANGUAGE sql VOLATILE SECURITY DEFINER
      SET search_path = public, pg_temp
      AS $$
        UPDATE outbox o
           SET available_at = now()
             + make_interval(secs => least(greatest(p_lease_seconds, 10), 3600))
          FROM (
            SELECT id FROM outbox
             WHERE processed_at IS NULL AND failed_at IS NULL AND available_at <= now()
             ORDER BY available_at
             LIMIT least(greatest(p_limit, 1), 500)
             FOR UPDATE SKIP LOCKED
          ) due
         WHERE o.id = due.id
        RETURNING o.id, o.lab_id, o.event_type
      $$;
    GRANT CREATE ON SCHEMA public TO aliquot_lookup;
    ALTER FUNCTION outbox_claim_due(integer, integer) OWNER TO aliquot_lookup;
    REVOKE CREATE ON SCHEMA public FROM aliquot_lookup;
    REVOKE ALL ON FUNCTION outbox_claim_due(integer, integer) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION outbox_claim_due(integer, integer) TO aliquot_app;
    """)


def downgrade() -> None:
    op.execute("""
    DROP FUNCTION outbox_claim_due(integer, integer);
    DROP TABLE outbox;
    """)
