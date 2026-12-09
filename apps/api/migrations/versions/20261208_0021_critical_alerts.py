"""Critical value alerts and their escalation (FLOWS §6, decision 045).

Revision ID: 0021
Revises: 0020
Created: 2026-12-08

- critical_alerts: one per critical result (CH or CL) when it is saved. It climbs a
  level when nobody acknowledges it in time: 1 the requesting doctor, 2 the section's
  Chief Scientists, 3 the Manager. Acknowledging stops it, with who, when and how.
  If the corrected value is no longer critical, the alert is withdrawn, not deleted.
- The patient's value isn't copied here: the alert points at the result row, which is
  never edited (results are versioned).
- alert_deliveries: each message or in-app notice an alert caused, per level. Filled
  by the messaging stage; in-app notices only until then.
- The worker finds due escalations across labs through one definer function,
  `critical_alerts_due`, which returns ids and labs only (like `outbox_claim_due`).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _tenant(table: str) -> str:
    return f"""
    ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
    ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
    CREATE POLICY {table}_tenant ON {table} FOR ALL TO aliquot_app
      USING (lab_id = app_current_lab_id()) WITH CHECK (lab_id = app_current_lab_id());
    """


def upgrade() -> None:
    op.execute(
        """
    CREATE TYPE alert_status AS ENUM ('open', 'acknowledged', 'withdrawn');

    CREATE TABLE critical_alerts (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      sample_id uuid NOT NULL,
      result_id uuid NOT NULL,
      section lab_section NOT NULL,
      parameter_code text NOT NULL,
      doctor_id uuid,
      status alert_status NOT NULL DEFAULT 'open',
      level smallint NOT NULL CHECK (level BETWEEN 1 AND 3),
      raised_at timestamptz NOT NULL DEFAULT now(),
      next_escalation_at timestamptz,
      acknowledged_at timestamptz,
      acknowledged_by uuid,
      acknowledged_how text CHECK (length(acknowledged_how) <= 300),
      closed_at timestamptz,
      CONSTRAINT critical_alerts_lab_id_id_key UNIQUE (lab_id, id),
      CONSTRAINT critical_alerts_once_per_result UNIQUE (lab_id, result_id),
      CONSTRAINT critical_alerts_lab_id_sample_id_fkey FOREIGN KEY (lab_id, sample_id)
        REFERENCES samples (lab_id, id),
      CONSTRAINT critical_alerts_lab_id_doctor_id_fkey FOREIGN KEY (lab_id, doctor_id)
        REFERENCES doctors (lab_id, id),
      CONSTRAINT critical_alerts_lab_id_acknowledged_by_fkey FOREIGN KEY (lab_id, acknowledged_by)
        REFERENCES users (lab_id, id),
      CONSTRAINT critical_alerts_ack_complete CHECK (
        (status = 'acknowledged') = (acknowledged_at IS NOT NULL)
      ),
      CONSTRAINT critical_alerts_open_escalates CHECK (
        status <> 'open' OR next_escalation_at IS NOT NULL OR level = 3
      )
    );
    -- The escalation sweep: open alerts, soonest due first.
    CREATE INDEX critical_alerts_due_idx ON critical_alerts (next_escalation_at)
      WHERE status = 'open';
    -- The alerts page and banner: a lab's open alerts.
    CREATE INDEX critical_alerts_open_idx ON critical_alerts (lab_id, section, raised_at)
      WHERE status = 'open';
    CREATE INDEX critical_alerts_sample_idx ON critical_alerts (lab_id, sample_id);
    """
        + _tenant("critical_alerts")
        + """
    GRANT SELECT, INSERT ON critical_alerts TO aliquot_app;
    GRANT UPDATE (status, level, next_escalation_at, acknowledged_at, acknowledged_by,
                  acknowledged_how, closed_at) ON critical_alerts TO aliquot_app;

    CREATE TABLE alert_deliveries (
      id uuid PRIMARY KEY,
      lab_id uuid NOT NULL REFERENCES labs (id),
      alert_id uuid NOT NULL,
      level smallint NOT NULL CHECK (level BETWEEN 1 AND 3),
      channel text NOT NULL CHECK (channel IN ('whatsapp', 'sms', 'in_app')),
      recipient text NOT NULL CHECK (length(recipient) <= 100),
      status text NOT NULL CHECK (status IN ('queued', 'sent', 'delivered', 'failed')),
      provider_message_id text,
      sent_at timestamptz,
      error text CHECK (length(error) <= 300),
      created_at timestamptz NOT NULL DEFAULT now(),
      CONSTRAINT alert_deliveries_lab_id_alert_id_fkey FOREIGN KEY (lab_id, alert_id)
        REFERENCES critical_alerts (lab_id, id)
    );
    CREATE INDEX alert_deliveries_alert_idx ON alert_deliveries (lab_id, alert_id);
    """
        + _tenant("alert_deliveries")
        + """
    GRANT SELECT, INSERT ON alert_deliveries TO aliquot_app;
    GRANT UPDATE (status, provider_message_id, sent_at, error) ON alert_deliveries
      TO aliquot_app;
    """
    )

    op.execute(
        """
    -- Due escalations across labs: ids and labs only.
    CREATE POLICY critical_alerts_lookup ON critical_alerts FOR SELECT TO aliquot_lookup
      USING (true);
    GRANT SELECT (id, lab_id, status, next_escalation_at) ON critical_alerts TO aliquot_lookup;
    CREATE FUNCTION critical_alerts_due(p_limit integer)
      RETURNS TABLE (id uuid, lab_id uuid)
      LANGUAGE sql STABLE SECURITY DEFINER
      SET search_path = public, pg_temp
      AS $$
        SELECT id, lab_id FROM critical_alerts
         WHERE status = 'open' AND next_escalation_at <= now()
         ORDER BY next_escalation_at
         LIMIT least(greatest(p_limit, 1), 500)
      $$;
    GRANT CREATE ON SCHEMA public TO aliquot_lookup;
    ALTER FUNCTION critical_alerts_due(integer) OWNER TO aliquot_lookup;
    REVOKE CREATE ON SCHEMA public FROM aliquot_lookup;
    REVOKE ALL ON FUNCTION critical_alerts_due(integer) FROM PUBLIC;
    GRANT EXECUTE ON FUNCTION critical_alerts_due(integer) TO aliquot_app;
    """
    )


def downgrade() -> None:
    op.execute("""
    DROP FUNCTION critical_alerts_due(integer);
    DROP TABLE alert_deliveries;
    DROP TABLE critical_alerts;
    DROP TYPE alert_status;
    """)
