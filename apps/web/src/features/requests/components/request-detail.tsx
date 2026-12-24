"use client";

import Link from "next/link";
import { useState } from "react";

import { Banner } from "@/components/ui/banner";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/choice";
import { Field, Textarea } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { usePatient } from "@/features/patients/queries";
import { useCollectSample } from "@/features/samples/queries";
import { PatientLinkAction } from "@/features/result-link/components/patient-link-action";
import { rejectionReasons, statusLabels, type RejectionReason } from "@/features/samples/schemas";
import { toApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format/dates";
import { sectionLabels } from "@/lib/format/labels";
import { formatKobo } from "@/lib/format/money";
import { formatAge, fullName, labToday, sexLabels } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import { newIdempotencyKey, useAllowPayLater, useRecordPayment, useRequest } from "../queries";
import { methodLabels, paymentLabels, type LabRequest } from "../schemas";

/** Request detail (PAGES.md 16): what was asked for, at what price, and payment. */
export function RequestDetail({ id }: { id: string }) {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const request = useRequest(lab, id);
  const patient = usePatient(lab, request.data?.patient_id ?? "");

  if (request.isPending) return <DetailSkeleton />;
  if (request.isError) {
    const missing = toApiError(request.error).status === 404;
    return (
      <div className="flex flex-col items-start gap-3">
        <h1 className="text-display font-medium">
          {missing ? "This request doesn't exist." : "We can't load this request right now."}
        </h1>
        {!missing && (
          <Button variant="link" onClick={() => void request.refetch()}>
            Try again
          </Button>
        )}
      </div>
    );
  }

  const r = request.data;
  const roles = session?.user.roles ?? [];
  return (
    <div className="flex max-w-4xl flex-col gap-10">
      <div className="flex flex-col gap-2">
        {patient.data && (
          <Link
            href={`/l/${lab}/patients/${r.patient_id}`}
            className="text-body text-ink-muted hover:text-ink"
          >
            ← {fullName(patient.data)}
          </Link>
        )}
        <h1 className="font-mono text-display font-medium">{r.lab_no}</h1>
        <p className="text-body-lg text-ink-secondary">
          {patient.data &&
            `${fullName(patient.data)} · ${sexLabels[patient.data.sex]}, ${formatAge(patient.data.date_of_birth, labToday(timezone))} · `}
          {formatDateTime(r.created_at, timezone)}
        </p>
        {r.priority === "stat" && (
          <p className="font-semibold text-eosin-text">STAT: urgent, first on the bench.</p>
        )}
      </div>

      <dl className="grid gap-x-10 gap-y-6 sm:grid-cols-2">
        <Fact
          label="Requesting doctor"
          value={
            r.doctor
              ? `${r.doctor.name}${r.doctor.facility ? ` · ${r.doctor.facility}` : ""}`
              : "Self-referred"
          }
        />
        <Fact label="Clinical details" value={r.clinical_details ?? "None given"} />
      </dl>

      <section className="flex flex-col gap-3">
        <h2 className="text-title font-medium">Tests</h2>
        <table className="w-full border-collapse text-left text-body">
          <thead>
            <tr className="border-b border-hairline text-caption text-ink-muted">
              <th scope="col" className="py-2 pr-6 font-normal">
                Test
              </th>
              <th scope="col" className="py-2 pr-6 font-normal">
                Section
              </th>
              <th scope="col" className="py-2 text-right font-normal">
                Price
              </th>
            </tr>
          </thead>
          <tbody>
            {r.items.map((item) => (
              <tr key={item.test_id} className="border-b border-hairline">
                <td className="py-2 pr-6">
                  {item.name}{" "}
                  <span className="font-mono text-caption text-ink-muted">{item.code}</span>
                </td>
                <td className="pr-6">{sectionLabels[item.section]}</td>
                <td className="text-right font-mono">{formatKobo(item.price_kobo)}</td>
              </tr>
            ))}
            <tr>
              <td className="py-3 pr-6 font-medium" colSpan={2}>
                Total
              </td>
              <td className="text-right font-mono font-medium">{formatKobo(r.amount_kobo)}</td>
            </tr>
          </tbody>
        </table>
        <p className="text-caption text-ink-muted">
          Prices as they were when the request was made.
        </p>
      </section>

      <Containers
        request={r}
        timezone={timezone}
        canCollect={roles.includes("front_desk") && r.payment_status !== "awaiting"}
        canSendLinks={roles.includes("front_desk") || roles.includes("manager")}
      />

      <section className="flex flex-col gap-4 border-t border-hairline pt-8">
        <h2 className="text-title font-medium">Payment</h2>
        <PaymentState request={r} timezone={timezone} />
        {r.payment_status !== "paid" && roles.includes("front_desk") && (
          <RecordPayment lab={lab} request={r} />
        )}
        {r.payment_status === "awaiting" && roles.includes("manager") && (
          <PayLater lab={lab} request={r} />
        )}
        {r.payment_status !== "awaiting" && (
          <Button asChild className="self-start">
            <Link href={`/l/${lab}/requests/${r.id}/labels`}>Print labels</Link>
          </Button>
        )}
      </section>
    </div>
  );
}

/**
 * The request's containers and where each one is (decision 035). Front Desk marks a
 * tube collected right after taking it; a rejected one shows why, beside its
 * recollection waiting for a new label.
 */
function Containers({
  request,
  timezone,
  canCollect,
  canSendLinks,
}: {
  request: LabRequest;
  timezone: string;
  canCollect: boolean;
  canSendLinks: boolean;
}) {
  const lab = useSessionStore((state) => state.session?.lab.slug ?? "");
  const collect = useCollectSample(lab);
  const [error, setError] = useState<string | null>(null);

  async function markCollected(id: string) {
    setError(null);
    try {
      await collect.mutateAsync(id);
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <section className="flex flex-col gap-3">
      <h2 className="text-title font-medium">Containers</h2>
      <FormError message={error} />
      <ul className="flex flex-col">
        {request.containers.map((c) => (
          <li
            key={c.barcode}
            aria-label={`Container ${c.barcode}`}
            className="flex flex-wrap items-baseline gap-x-6 gap-y-1 border-b border-hairline py-2"
          >
            <span className={c.status === "rejected" ? "font-mono line-through" : "font-mono"}>
              {c.barcode}
            </span>
            <span>
              {c.specimen_name}: {c.container}
            </span>
            <span className="text-ink-secondary">{c.tests.join(", ")}</span>
            <span className="ml-auto">
              {c.status === "awaiting_collection" && canCollect ? (
                <Button
                  variant="link"
                  pending={collect.isPending && collect.variables === c.id}
                  pendingLabel="Saving…"
                  onClick={() => void markCollected(c.id)}
                >
                  Mark collected
                </Button>
              ) : c.status === "rejected" ? (
                <span className="text-eosin-text">
                  Rejected
                  {c.rejection_reason &&
                    `: ${rejectionReasons[c.rejection_reason as RejectionReason].toLowerCase()}`}
                </span>
              ) : c.status === "collected" && c.collected_at ? (
                <span>Collected {formatDateTime(c.collected_at, timezone)}</span>
              ) : c.status === "released" ? (
                <span className="flex items-baseline gap-4">
                  {statusLabels[c.status]}
                  <Link
                    href={`/l/${lab}/samples/${c.id}/report/latest?request=${request.id}`}
                    className="text-body font-medium text-ink underline underline-offset-4 hover:text-ink-secondary"
                  >
                    Print report
                  </Link>
                  {canSendLinks && (
                    <PatientLinkAction
                      lab={lab}
                      sampleId={c.id}
                      barcode={c.barcode}
                      timezone={timezone}
                    />
                  )}
                </span>
              ) : (
                <span className={c.status === "awaiting_collection" ? "text-ink-muted" : undefined}>
                  {statusLabels[c.status]}
                </span>
              )}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1 border-b border-hairline pb-4">
      <dt className="text-caption text-ink-muted">{label}</dt>
      <dd className="text-body-lg">{value}</dd>
    </div>
  );
}

function PaymentState({ request, timezone }: { request: LabRequest; timezone: string }) {
  if (request.payment_status === "paid") {
    return (
      <Banner severity="success">
        Paid {formatKobo(request.amount_kobo)} by{" "}
        {request.payment_method === "pos"
          ? "POS"
          : methodLabels[request.payment_method ?? "cash"].toLowerCase()}
        {request.paid_at && `, ${formatDateTime(request.paid_at, timezone)}`}. Labels can be
        printed.
      </Banner>
    );
  }
  if (request.payment_status === "pay_later") {
    return (
      <Banner severity="info">
        Pay later, allowed by the lab manager: {request.pay_later_reason}. Labels can be printed.
      </Banner>
    );
  }
  return (
    <Banner severity="warning">
      {paymentLabels.awaiting}: {formatKobo(request.amount_kobo)}. Labels print once it&apos;s paid,
      or once a manager allows pay later.
    </Banner>
  );
}

/** Front Desk takes the full total, the amount shown here (decision 031). */
function RecordPayment({ lab, request }: { lab: string; request: LabRequest }) {
  const pay = useRecordPayment(lab, request.id);
  const [method, setMethod] = useState<"cash" | "transfer" | "pos" | "">("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    if (!method) {
      setError("Choose how they paid.");
      return;
    }
    try {
      await pay.mutateAsync({
        values: { method, amount_kobo: request.amount_kobo },
        key: newIdempotencyKey(),
      });
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <div className="flex flex-wrap items-end gap-6">
      <Field label="Paid by" error={error ?? undefined} className="w-56">
        <Select value={method} onChange={(event) => setMethod(event.target.value as typeof method)}>
          <option value="">Choose…</option>
          <option value="cash">Cash</option>
          <option value="transfer">Bank transfer</option>
          <option value="pos">POS</option>
        </Select>
      </Field>
      <Button
        size="lg"
        pending={pay.isPending}
        pendingLabel="Recording…"
        onClick={() => void submit()}
      >
        Record payment of {formatKobo(request.amount_kobo)}
      </Button>
    </div>
  );
}

/** A Manager lets a corporate or HMO patient pay later (FLOWS §3). */
function PayLater({ lab, request }: { lab: string; request: LabRequest }) {
  const allow = useAllowPayLater(lab, request.id);
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    if (reason.trim().length < 3) {
      setError("Say why, for example the HMO or company.");
      return;
    }
    try {
      await allow.mutateAsync({ values: reason.trim(), key: newIdempotencyKey() });
      setOpen(false);
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <>
      <Button variant="link" className="self-start" onClick={() => setOpen(true)}>
        Allow pay later
      </Button>
      <Modal
        open={open}
        onOpenChange={setOpen}
        title="Allow pay later?"
        description={`Labels can then print before ${formatKobo(request.amount_kobo)} is paid. Front desk records the payment when it comes.`}
      >
        <div className="flex flex-col gap-5">
          <Field
            label="Reason"
            hint="The HMO or company, kept in the audit log."
            error={error ?? undefined}
          >
            <Textarea rows={2} value={reason} onChange={(event) => setReason(event.target.value)} />
          </Field>
          <div className="flex items-center gap-6">
            <Button
              size="lg"
              pending={allow.isPending}
              pendingLabel="Saving…"
              onClick={() => void submit()}
            >
              Allow pay later
            </Button>
            <Button variant="link" onClick={() => setOpen(false)}>
              Keep as is
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}

function DetailSkeleton() {
  return (
    <SkeletonGroup label="Loading request">
      <div className="flex max-w-4xl flex-col gap-8">
        <Skeleton className="h-12 w-64" />
        <Skeleton className="h-5 w-80" />
        <Skeleton className="h-32 w-full" />
        <Skeleton className="h-20 w-full" />
      </div>
    </SkeletonGroup>
  );
}
