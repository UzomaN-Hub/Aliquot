"use client";

import dynamic from "next/dynamic";
import { useRef, useState } from "react";

import { Banner } from "@/components/ui/banner";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/choice";
import { Field, Input, Textarea } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { toApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format/dates";
import { sectionLabels } from "@/lib/format/labels";
import { formatAge, labToday } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import { findSample } from "../api";
import { useReceiveSample, useRejectSample } from "../queries";
import {
  BARCODE,
  cleanBarcode,
  rejectionReasons,
  statusLabels,
  type RejectionReason,
  type Sample,
} from "../schemas";

type Done = { barcode: string; outcome: string };

// Loaded only when someone opens the camera (FRONTEND.md: heavy parts load on demand).
const CameraScanner = dynamic(() => import("./camera-scanner"), { ssr: false });

/**
 * Sample reception (PAGES.md 19, FLOWS §4.1, decision 035). A USB scanner types the
 * barcode and presses Enter, so the field is the whole workflow: scan, check, Receive,
 * and the field is ready for the next tube.
 */
export function Reception() {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const mySections = session?.user.sections ?? [];
  const input = useRef<HTMLInputElement>(null);
  const [code, setCode] = useState("");
  const [looking, setLooking] = useState(false);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [sample, setSample] = useState<Sample | null>(null);
  const [done, setDone] = useState<Done[]>([]);
  const [notice, setNotice] = useState<string | null>(null);
  const receive = useReceiveSample(lab);
  const [actionError, setActionError] = useState<string | null>(null);
  const [camera, setCamera] = useState(false);

  function nextTube(outcome: Done) {
    setDone((list) => [outcome, ...list]);
    setSample(null);
    setCode("");
    input.current?.focus();
  }

  async function look(event: React.FormEvent) {
    event.preventDefault();
    await find(code);
  }

  async function find(raw: string) {
    const barcode = cleanBarcode(raw);
    setLookupError(null);
    setActionError(null);
    setNotice(null);
    if (!BARCODE.test(barcode)) {
      setLookupError("That isn't a sample barcode. It looks like 261202-0001-CP1.");
      return;
    }
    setLooking(true);
    try {
      setSample(await findSample(lab, barcode));
    } catch (failure) {
      setSample(null);
      setLookupError(toApiError(failure).message);
    } finally {
      setLooking(false);
    }
  }

  async function onReceive(target: Sample) {
    setActionError(null);
    try {
      const received = await receive.mutateAsync(target.id);
      const due = received.due_at ? `, due ${formatDateTime(received.due_at, timezone)}` : "";
      setNotice(`Received ${received.barcode}${due}.`);
      nextTube({ barcode: received.barcode, outcome: "Received" });
    } catch (failure) {
      setActionError(toApiError(failure).message);
    }
  }

  const mine = sample ? mySections.includes(sample.section) : false;

  return (
    <div className="flex max-w-4xl flex-col gap-10">
      <div className="flex flex-col gap-2">
        <h1 className="text-display font-medium">Reception</h1>
        <p className="text-body-lg text-ink-secondary">
          Scan a sample&apos;s label, or type its barcode. Check it, then receive or reject it.
        </p>
      </div>

      <form noValidate onSubmit={(event) => void look(event)} className="flex items-end gap-6">
        <Field
          label="Barcode"
          hint="Like 261202-0001-CP1. A scanner fills it in and presses Enter for you."
          error={lookupError ?? undefined}
          className="w-full max-w-md"
        >
          <Input
            ref={input}
            size="lg"
            mono
            autoFocus
            autoComplete="off"
            spellCheck={false}
            value={code}
            onChange={(event) => setCode(event.target.value)}
          />
        </Field>
        <Button type="submit" variant="link" size="lg" pending={looking} pendingLabel="Finding…">
          Find
        </Button>
        {!camera && (
          <Button variant="link" size="lg" onClick={() => setCamera(true)}>
            Use camera
          </Button>
        )}
      </form>

      {camera && (
        <CameraScanner
          onClose={() => setCamera(false)}
          onCode={(scanned) => {
            setCamera(false);
            setCode(scanned);
            void find(scanned);
          }}
        />
      )}

      {notice && <Banner severity="success">{notice}</Banner>}

      {sample && (
        <section
          aria-label={`Sample ${sample.barcode}`}
          className="flex animate-rise flex-col gap-6 border-t border-hairline pt-8"
        >
          <div className="flex flex-col gap-1">
            <p className="flex flex-wrap items-baseline gap-x-4 font-mono text-figure">
              {sample.barcode}
              {sample.request.priority === "stat" && (
                <span className="font-sans text-body font-semibold text-eosin-text">STAT</span>
              )}
            </p>
            <p className="text-title font-medium">{sample.patient.name}</p>
            <p className="text-body text-ink-secondary">
              {sample.patient.sex === "F" ? "Female" : "Male"},{" "}
              {formatAge(sample.patient.date_of_birth, labToday(timezone))}
              {sample.patient.dob_estimated && " (estimated)"} · Lab no. {sample.request.lab_no}
            </p>
          </div>
          <dl className="grid gap-x-10 gap-y-4 sm:grid-cols-2">
            <Fact label="Section" value={sectionLabels[sample.section]} />
            <Fact label="Container" value={`${sample.specimen_name}: ${sample.container}`} />
            <Fact label="Tests" value={sample.tests.join(", ")} />
            <Fact
              label="Collected"
              value={
                sample.collected_at
                  ? formatDateTime(sample.collected_at, timezone)
                  : "Not marked collected"
              }
            />
            {sample.request.clinical_details && (
              <Fact label="Clinical details" value={sample.request.clinical_details} />
            )}
            {sample.recollection_of && (
              <Fact label="Recollection of" value={sample.recollection_of} mono />
            )}
          </dl>

          <FormError message={actionError} />
          <Next
            sample={sample}
            mine={mine}
            timezone={timezone}
            receiving={receive.isPending}
            onReceive={() => void onReceive(sample)}
            onRejected={(rejected) => {
              setNotice(
                `Rejected ${rejected.barcode}. Front Desk recollects it as ${rejected.recollection}.`,
              );
              nextTube({ barcode: rejected.barcode, outcome: "Rejected" });
            }}
          />
        </section>
      )}

      <section aria-labelledby="this-session" className="flex flex-col gap-3">
        <h2 id="this-session" className="text-title font-medium">
          This session
        </h2>
        {done.length === 0 ? (
          <p className="text-body text-ink-muted">Nothing received or rejected yet.</p>
        ) : (
          <ul className="flex flex-col">
            {done.map((item, index) => (
              <li
                key={`${item.barcode}-${index}`}
                className="flex items-baseline justify-between border-b border-hairline py-2"
              >
                <span className="font-mono">{item.barcode}</span>
                <span className={item.outcome === "Rejected" ? "text-eosin-text" : undefined}>
                  {item.outcome}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

/** What can happen to this sample now, or why nothing can. */
function Next({
  sample,
  mine,
  timezone,
  receiving,
  onReceive,
  onRejected,
}: {
  sample: Sample;
  mine: boolean;
  timezone: string;
  receiving: boolean;
  onReceive: () => void;
  onRejected: (sample: Sample) => void;
}) {
  if (!mine) {
    return (
      <Banner severity="warning">
        This sample belongs to {sectionLabels[sample.section]}. Pass it to that bench.
      </Banner>
    );
  }
  if (sample.status === "awaiting_collection") {
    return (
      <Banner severity="warning">
        Front Desk hasn&apos;t marked this sample collected yet. Ask them to mark it before you
        receive it.
      </Banner>
    );
  }
  if (sample.status === "rejected") {
    return (
      <Banner severity="info">
        Rejected
        {sample.rejection_reason &&
          ` (${rejectionReasons[sample.rejection_reason as RejectionReason].toLowerCase()})`}
        {sample.rejected_at && `, ${formatDateTime(sample.rejected_at, timezone)}`}.
        {sample.recollection && ` Its recollection is ${sample.recollection}.`}
      </Banner>
    );
  }
  if (sample.status === "collected") {
    return (
      <div className="flex flex-wrap items-center gap-8">
        <Button size="lg" pending={receiving} pendingLabel="Receiving…" onClick={onReceive}>
          Receive sample
        </Button>
        <RejectSample sample={sample} onRejected={onRejected} />
      </div>
    );
  }
  if (sample.status === "received") {
    return (
      <div className="flex flex-col items-start gap-4">
        <Banner severity="info">
          {statusLabels.received}
          {sample.received_at && ` ${formatDateTime(sample.received_at, timezone)}`}
          {sample.due_at && `, due ${formatDateTime(sample.due_at, timezone)}`}.
        </Banner>
        <RejectSample sample={sample} onRejected={onRejected} />
      </div>
    );
  }
  return <Banner severity="info">{statusLabels[sample.status]}.</Banner>;
}

function RejectSample({
  sample,
  onRejected,
}: {
  sample: Sample;
  onRejected: (sample: Sample) => void;
}) {
  const lab = useSessionStore((state) => state.session?.lab.slug ?? "");
  const reject = useRejectSample(lab);
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState<RejectionReason | "">("");
  const [note, setNote] = useState("");
  const [errors, setErrors] = useState<{ reason?: string; note?: string; form?: string }>({});

  async function submit() {
    const found: typeof errors = {};
    if (!reason) found.reason = "Choose what was wrong with the sample.";
    if (reason === "other" && !note.trim()) found.note = "Say what was wrong with the sample.";
    setErrors(found);
    if (found.reason || found.note || !reason) return;
    try {
      const rejected = await reject.mutateAsync({
        id: sample.id,
        reason,
        note: note.trim() || undefined,
      });
      setOpen(false);
      onRejected(rejected);
    } catch (failure) {
      setErrors({ form: toApiError(failure).message });
    }
  }

  return (
    <>
      <Button variant="link" className="text-eosin-text" onClick={() => setOpen(true)}>
        Reject sample
      </Button>
      <Modal
        open={open}
        onOpenChange={setOpen}
        title={`Reject ${sample.barcode}?`}
        description="Front Desk is asked to collect it again: a new container, with a new label, on the same request."
      >
        <div className="flex flex-col gap-5">
          <FormError message={errors.form ?? null} />
          <Field label="Reason" error={errors.reason}>
            <Select
              value={reason}
              onChange={(event) => setReason(event.target.value as RejectionReason | "")}
            >
              <option value="">Choose…</option>
              {Object.entries(rejectionReasons).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field
            label="Note"
            optional={reason !== "other"}
            hint="Kept on the sample's timeline."
            error={errors.note}
          >
            <Textarea rows={2} value={note} onChange={(event) => setNote(event.target.value)} />
          </Field>
          <div className="flex items-center gap-6">
            <Button
              size="lg"
              pending={reject.isPending}
              pendingLabel="Rejecting…"
              onClick={() => void submit()}
            >
              Reject sample
            </Button>
            <Button variant="link" onClick={() => setOpen(false)}>
              Keep it
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}

function Fact({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex flex-col gap-1 border-b border-hairline pb-3">
      <dt className="text-caption text-ink-muted">{label}</dt>
      <dd className={mono ? "font-mono text-body-lg" : "text-body-lg"}>{value}</dd>
    </div>
  );
}
