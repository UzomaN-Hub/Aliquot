"""Housekeeping: purge expired idempotency keys and finished jobs (decision 063).

Revision ID: 0031
Revises: 0030
Created: 2026-12-15

Idempotency keys only need to live as long as a client might retry (minutes); finished
outbox jobs only as long as someone might investigate them. Neither is a clinical
record. The worker deletes them daily, across all labs, through ONE function owned by
the narrow lookup role (like `outbox_claim_due`, decision 040). The role gains DELETE on
exactly these rows and nothing else:
- lab idempotency keys older than the cut-off;
- outbox events that finished successfully (failed ones stay for the console);
- console idempotency keys older than the cut-off.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0031"
down_revision: str | None = "0030"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("""
    -- A DELETE that filters on a column also needs to SEE the rows: a read policy too,
    -- with the grant below limited to the one date column.
    CREATE POLICY idempotency_keys_purge_read ON idempotency_keys FOR SELECT TO aliquot_lookup
      USING (true);
    CREATE POLICY idempotency_keys_purge ON idempotency_keys FOR DELETE TO aliquot_lookup
      USING (true);
    GRANT SELECT (created_at), DELETE ON idempotency_keys TO aliquot_lookup;

    -- outbox_lookup (0017) already lets the lookup role see every row.
    GRANT SELECT (processed_at), DELETE ON outbox TO aliquot_lookup;

    CREATE POLICY platform_idempotency_keys_purge_read ON platform_idempotency_keys
      FOR SELECT TO aliquot_lookup USING (true);
    CREATE POLICY platform_idempotency_keys_purge ON platform_idempotency_keys
      FOR DELETE TO aliquot_lookup USING (true);
    GRANT SELECT (created_at), DELETE ON platform_idempotency_keys TO aliquot_lookup;

    CREATE FUNCTION housekeeping_purge(p_keep_days integer)
      RETURNS TABLE (purged_keys bigint, purged_jobs bigint, purged_console_keys bigint)
      LANGUAGE plpgsql VOLATILE SECURITY DEFINER
      SET search_path = public, pg_temp
      AS $$
      DECLARE
        cutoff timestamptz := now() - make_interval(days => greatest(p_keep_days, 1));
      BEGIN
        DELETE FROM idempotency_keys WHERE created_at < cutoff;
        GET DIAGNOSTICS purged_keys = ROW_COUNT;
        DELETE FROM outbox WHERE processed_at IS NOT NULL AND processed_at < cutoff;
        GET DIAGNOSTICS purged_jobs = ROW_COUNT;
        DELETE FROM platform_idempotency_keys WHERE created_at < cutoff;
        GET DIAGNOSTICS purged_console_keys = ROW_COUNT;
        RETURN NEXT;
      END $$;
    GRANT CREATE ON SCHEMA public TO aliquot_lookup;
    ALTER FUNCTION housekeeping_purge(integer) OWNER TO aliquot_lookup;
    REVOKE CREATE ON SCHEMA public FROM aliquot_lookup;
    REVOKE ALL ON FUNCTION housekeeping_purge(integer) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION housekeeping_purge(integer) TO aliquot_app;
    """)


def downgrade() -> None:
    op.execute("""
    DROP FUNCTION housekeeping_purge(integer);
    REVOKE SELECT (created_at), DELETE ON platform_idempotency_keys FROM aliquot_lookup;
    DROP POLICY platform_idempotency_keys_purge ON platform_idempotency_keys;
    DROP POLICY platform_idempotency_keys_purge_read ON platform_idempotency_keys;
    REVOKE SELECT (processed_at), DELETE ON outbox FROM aliquot_lookup;
    REVOKE SELECT (created_at), DELETE ON idempotency_keys FROM aliquot_lookup;
    DROP POLICY idempotency_keys_purge ON idempotency_keys;
    DROP POLICY idempotency_keys_purge_read ON idempotency_keys;
    """)
