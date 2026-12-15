"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Textarea } from "@/components/ui/field";
import { Flag, type ResultFlag } from "@/components/ui/flag";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatBenchTime, formatDateTime } from "@/lib/format/dates";
import { sectionLabels } from "@/lib/format/labels";
import { telLink, whatsappLink } from "@/lib/messaging/whatsapp";
import { useSessionStore } from "@/stores/session";

import { useAcknowledge, useAlerts } from "../queries";
import { levelLabels, type Alert } from "../schemas";

const QUICK = ["Phoned the requesting doctor", "Told the doctor in person", "Doctor already aware"];

/**
 * Critical alerts (PAGES 10, FLOWS §6, decision 045): open alerts first, oldest at the
 * top, each with the patient, value, doctor and where the escalation stands; then
 * those closed in the last 7 days. Acknowledging stops the escalation and records how.
 */
export function AlertsPage() {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const alerts = useAlerts(lab);
  const [acknowledging, setAcknowledging] = useState<Alert | null>(null);
  const [done, setDone] = useState<string | null>(null);

  return (
    <div className="flex flex-col gap-10">
      <header className="flex flex-col gap-2">
        <h1 className="text-title font-medium">Critical alerts</h1>
        <p className="max-w-2xl text-body text-ink-secondary">
          A critical result raises an alert as soon as it is saved. If nobody acknowledges it in
          time, it moves on: requesting doctor, then Chief Scientists, then the Manager.
        </p>
      </header>

      {done && (
        <p role="status" className="text-body text-ink-secondary">
          {done}
        </p>
      )}

      {alerts.isPending ? (
        <SkeletonGroup label="Loading critical alerts">
          <div className="flex flex-col gap-2">
            {Array.from({ length: 3 }, (_, i) => (
              <Skeleton key={i} className="h-16 w-full max-w-4xl" />
            ))}
          </div>
        </SkeletonGroup>
      ) : alerts.isError ? (
        <FormError message={alerts.error.message} />
      ) : (
        <>
          <section aria-labelledby="open-heading" className="flex flex-col gap-3">
            <h2 id="open-heading" className="text-body-lg font-semibold">
              Waiting ({alerts.data.open.length})
            </h2>
            {alerts.data.open.length === 0 ? (
              <EmptyState message="No critical result is waiting. Every alert has been acknowledged." />
            ) : (
              <ul className="flex max-w-4xl flex-col divide-y divide-hairline border-y border-hairline">
                {alerts.data.open.map((alert) => (
                  <AlertRow key={alert.id} alert={alert} timezone={timezone}>
                    <Button
                      variant="link"
                      onClick={() => {
                        setDone(null);
                        setAcknowledging(alert);
                      }}
                    >
                      Acknowledge
                    </Button>
                  </AlertRow>
                ))}
              </ul>
            )}
          </section>

          {alerts.data.recent.length > 0 && (
            <section aria-labelledby="recent-heading" className="flex flex-col gap-3">
              <h2 id="recent-heading" className="text-body-lg font-semibold">
                Closed in the last 7 days
              </h2>
              <ul className="flex max-w-4xl flex-col divide-y divide-hairline border-y border-hairline">
                {alerts.data.recent.map((alert) => (
                  <AlertRow key={alert.id} alert={alert} timezone={timezone} />
                ))}
              </ul>
            </section>
          )}
        </>
      )}

      {acknowledging && (
        <AcknowledgeDialog
          lab={lab}
          alert={acknowledging}
          onClose={() => setAcknowledging(null)}
          onDone={(message) => {
            setAcknowledging(null);
            setDone(message);
          }}
        />
      )}
    </div>
  );
}

function AlertRow({
  alert,
  timezone,
  children,
}: {
  alert: Alert;
  timezone: string;
  children?: React.ReactNode;
}) {
  return (
    <li
      aria-label={`${alert.parameter} for ${alert.patient_name}`}
      className="flex flex-wrap items-start gap-x-8 gap-y-2 py-4"
    >
      <div className="flex min-w-48 flex-col">
        <span className="flex items-baseline gap-2">
          <span className="font-mono text-body-lg font-semibold">{alert.value}</span>
          <span className="font-mono text-body text-ink-muted">{alert.unit}</span>
          <Flag flag={alert.flag as ResultFlag} />
        </span>
        <span className="text-body">{alert.parameter}</span>
      </div>
      <div className="flex min-w-56 flex-1 flex-col">
        <span className="font-medium">{alert.patient_name}</span>
        <span className="text-caption text-ink-muted">
          <span className="font-mono">{alert.barcode}</span> · {sectionLabels[alert.section]}
        </span>
        {alert.doctor ? (
          <>
            <span className="text-caption text-ink-secondary">
              Requested by {alert.doctor.name}
              {alert.doctor.phone && ` · ${alert.doctor.phone}`}
            </span>
            {alert.status === "open" && <ReachDoctor alert={alert} />}
          </>
        ) : (
          <span className="text-caption text-ink-muted">No requesting doctor recorded</span>
        )}
      </div>
      <div className="flex min-w-48 flex-col text-caption">
        {alert.status === "open" ? (
          <>
            <span className="text-eosin-text">{levelLabels[alert.level]}</span>
            <span className="text-ink-muted">
              Raised {formatBenchTime(alert.raised_at, timezone)}
              {alert.next_escalation_at &&
                ` · moves on at ${formatDateTime(alert.next_escalation_at, timezone)}`}
            </span>
          </>
        ) : alert.status === "acknowledged" ? (
          <>
            <span>
              Acknowledged by {alert.acknowledged_by ?? "a former staff member"}
              {alert.acknowledged_at && `, ${formatDateTime(alert.acknowledged_at, timezone)}`}
            </span>
            <span className="text-ink-muted">{alert.acknowledged_how}</span>
          </>
        ) : (
          <span className="text-ink-muted">Withdrawn: the value was corrected</span>
        )}
      </div>
      {children && <div className="self-center">{children}</div>}
    </li>
  );
}

function AcknowledgeDialog({
  lab,
  alert,
  onClose,
  onDone,
}: {
  lab: string;
  alert: Alert;
  onClose: () => void;
  onDone: (message: string) => void;
}) {
  const acknowledge = useAcknowledge(lab);
  const [how, setHow] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    if (how.trim().length < 3) {
      setError("Say how it was handled, e.g. who you phoned.");
      return;
    }
    try {
      await acknowledge.mutateAsync({ id: alert.id, how: how.trim() });
      onDone(`Acknowledged: ${alert.parameter} for ${alert.patient_name}. The escalation stopped.`);
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Acknowledge ${alert.parameter} ${alert.value}`}
      description={`${alert.patient_name}. Record how the result was handled; this stops the escalation and is kept in the audit log.`}
    >
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {QUICK.map((text) => (
            <Button key={text} variant="link" onClick={() => setHow(text)}>
              {text}
            </Button>
          ))}
        </div>
        <Field label="How it was handled" error={error ?? undefined}>
          <Textarea rows={3} value={how} onChange={(e) => setHow(e.target.value)} />
        </Field>
        <div>
          <Button
            size="lg"
            pending={acknowledge.isPending}
            pendingLabel="Saving…"
            onClick={() => void submit()}
          >
            Acknowledge
          </Button>
        </div>
      </div>
    </Modal>
  );
}

/**
 * One tap to reach the requesting doctor (decision 061): a phone call, or the lab's own
 * WhatsApp with the critical result typed in. Nothing is sent until staff press send.
 */
function ReachDoctor({ alert }: { alert: Alert }) {
  const labName = useSessionStore((state) => state.session?.lab.name ?? "the lab");
  const phone = alert.doctor?.phone ?? null;
  const call = telLink(phone);
  const message =
    `Critical result from ${labName}: ${alert.patient_name}, lab no. ${alert.lab_no}. ` +
    `${alert.parameter} ${alert.value}${alert.unit ? ` ${alert.unit}` : ""} (${alert.flag}). ` +
    "Please call the lab.";
  const chat = whatsappLink(phone, message);
  if (!call && !chat) return null;
  const linkClass = "font-medium text-ink underline underline-offset-4";
  return (
    <span className="flex gap-4 text-caption">
      {call && (
        <a href={call} className={linkClass}>
          Call the doctor
        </a>
      )}
      {chat && (
        <a href={chat} target="_blank" rel="noopener noreferrer" className={linkClass}>
          WhatsApp the doctor
        </a>
      )}
    </span>
  );
}
