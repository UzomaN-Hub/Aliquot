"use client";

import Link from "next/link";
import { useState } from "react";

import { Banner } from "@/components/ui/banner";
import { Button } from "@/components/ui/button";
import { Field, Textarea } from "@/components/ui/field";
import { Flag, FlagKey } from "@/components/ui/flag";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatBenchTime, formatDate, formatDateTime } from "@/lib/format/dates";
import { sectionLabels } from "@/lib/format/labels";
import { formatAge, labToday } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import { ReportsPanel } from "@/features/delivery/components/reports-panel";

import { rangeText } from "../clinical";
import { useSendBack, useSheet, useVerify } from "../queries";
import type { Sheet } from "../schemas";

/**
 * Result review and verify (PAGES.md 25, FLOWS §5, decision 038). Read-only: the
 * values, their flags and ranges, the patient's previous released value beside each,
 * and who entered them. A Chief Scientist of the section verifies and releases (own
 * entries included, recorded by name), or sends it back to the bench with a note.
 */
export function ReviewSheet({ sampleId }: { sampleId: string }) {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const sheet = useSheet(lab, sampleId);
  const verify = useVerify(lab, sampleId);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  const back = (
    <Link href={`/l/${lab}/verification`} className="text-body text-ink-muted hover:text-ink">
      ← Verification
    </Link>
  );

  if (sheet.isPending) {
    return (
      <SkeletonGroup label="Loading the results">
        <div className="flex flex-col gap-6">
          <Skeleton className="h-10 w-72" />
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-9 w-full max-w-4xl" />
          ))}
        </div>
      </SkeletonGroup>
    );
  }
  if (sheet.isError) {
    return (
      <div className="flex flex-col items-start gap-3">
        {back}
        <h1 className="text-title font-medium">We can&apos;t open these results.</h1>
        <p className="text-body-lg text-ink-secondary">{toApiError(sheet.error).message}</p>
      </div>
    );
  }

  const data = sheet.data;
  const patient = data.patient;

  async function onVerify() {
    setError(null);
    try {
      await verify.mutateAsync();
      setDone("Verified and released.");
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <div className="flex max-w-5xl flex-col gap-8">
      <div className="flex flex-col gap-2">
        {back}
        <p className="flex flex-wrap items-baseline gap-x-4 font-mono text-figure">
          {data.barcode}
          {data.is_stat && (
            <span className="font-sans text-body font-semibold text-eosin-text">STAT</span>
          )}
        </p>
        <h1 className="text-display font-medium">{patient.name}</h1>
        <p className="text-body text-ink-secondary">
          {patient.sex === "F" ? "Female" : "Male"},{" "}
          {formatAge(patient.date_of_birth, labToday(timezone))}
          {patient.dob_estimated && " (estimated)"} · Lab no. {data.lab_no} ·{" "}
          {sectionLabels[data.section]}
        </p>
        {data.clinical_details && (
          <p className="text-body text-ink-secondary">Clinical details: {data.clinical_details}</p>
        )}
        {data.entered_by.length > 0 && (
          <p className="text-body text-ink-secondary">
            Entered by {data.entered_by.join(", ")}
            {data.entered_at && `, ${formatDateTime(data.entered_at, timezone)}`}
          </p>
        )}
      </div>

      {data.amended && (
        <Banner severity="warning">
          Amended after release
          {data.amended_by && ` by ${data.amended_by}`}
          {data.amended_at && `, ${formatDateTime(data.amended_at, timezone)}`}. Changed values show
          what they replaced and why.
        </Banner>
      )}
      {data.status === "released" && (
        <Banner severity="success">
          {done ?? "Released."}
          {data.verified_by && ` Verified by ${data.verified_by}`}
          {data.released_at && `, ${formatDateTime(data.released_at, timezone)}`}.
        </Banner>
      )}
      {data.status === "in_progress" && data.sent_back && (
        <Banner severity="info">Sent back to the bench: {data.sent_back}</Banner>
      )}
      <FormError message={error} />

      {data.tests.map((test) => (
        <section
          key={test.id}
          aria-labelledby={`review-${test.id}`}
          className="flex flex-col gap-2"
        >
          <h2 id={`review-${test.id}`} className="text-title font-medium">
            {test.name}
          </h2>
          <table className="w-full table-fixed border-collapse text-left text-body">
            <colgroup>
              <col className="w-[28%]" />
              <col className="w-[14%]" />
              <col className="w-[13%]" />
              <col className="w-[8%]" />
              <col className="w-[15%]" />
              <col className="w-[22%]" />
            </colgroup>
            <thead>
              <tr className="border-b border-hairline text-caption text-ink-muted">
                <th scope="col" className="py-2 pr-4 font-normal">
                  Parameter
                </th>
                <th scope="col" className="py-2 pr-4 font-normal">
                  Result
                </th>
                <th scope="col" className="py-2 pr-4 font-normal">
                  Unit
                </th>
                <th scope="col" className="py-2 pr-4 font-normal">
                  Flag
                </th>
                <th scope="col" className="py-2 pr-4 font-normal">
                  Reference range
                </th>
                <th scope="col" className="py-2 font-normal">
                  Previous
                </th>
              </tr>
            </thead>
            <tbody>
              {test.parameters.map((p) => (
                <tr key={p.id} className="h-10 border-b border-hairline align-middle">
                  <th scope="row" className="truncate pr-4 font-normal" title={p.name}>
                    {p.name}
                    {p.formula && (
                      <span className="ml-2 text-caption text-ink-muted">Calculated</span>
                    )}
                  </th>
                  <td
                    className={
                      p.current?.flag === "CH" || p.current?.flag === "CL"
                        ? "pr-4 font-mono font-semibold text-eosin-text"
                        : "pr-4 font-mono"
                    }
                  >
                    {p.current?.value ?? "—"}
                    {p.current?.was && (
                      <span
                        className="ml-2 font-sans text-caption font-normal text-ink-muted"
                        title={p.current.amend_reason ?? undefined}
                      >
                        was {p.current.was}
                      </span>
                    )}
                  </td>
                  <td className="truncate pr-4 text-ink-secondary">{p.unit ?? ""}</td>
                  <td className="pr-4">{p.current?.flag && <Flag flag={p.current.flag} />}</td>
                  <td className="truncate pr-4 font-mono text-ink-secondary">
                    {p.range ? (
                      rangeText(p.range)
                    ) : p.range_note ? (
                      <span className="font-sans text-caption">No range for this age</span>
                    ) : (
                      ""
                    )}
                  </td>
                  <td className="truncate text-ink-secondary">
                    <Previous previous={p.previous ?? null} timezone={timezone} />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ))}
      <FlagKey />

      {data.tests.some((t) => t.parameters.some((p) => p.current?.amend_reason)) && (
        <div className="flex flex-col gap-1 text-body text-ink-secondary">
          {[
            ...new Set(
              data.tests.flatMap((t) =>
                t.parameters.flatMap((p) =>
                  p.current?.amend_reason ? [p.current.amend_reason] : [],
                ),
              ),
            ),
          ].map((why) => (
            <p key={why}>Reason for amendment: {why}</p>
          ))}
        </div>
      )}
      {data.status === "released" && (
        <ReportsPanel lab={lab} sampleId={data.sample_id} timezone={timezone} />
      )}
      {data.can_amend && (
        <div className="border-t border-hairline pt-6">
          <Button variant="link" asChild>
            <Link href={`/l/${lab}/samples/${data.sample_id}/amend`}>Amend results</Link>
          </Button>
        </div>
      )}
      {data.can_verify && (
        <div className="flex flex-wrap items-center gap-8 border-t border-hairline pt-6">
          <Button
            size="lg"
            pending={verify.isPending}
            pendingLabel="Releasing…"
            onClick={() => void onVerify()}
          >
            Verify and release
          </Button>
          <SendBack lab={lab} sheet={data} />
          <p className="text-caption text-ink-muted">
            Releasing records you as the verifier and makes the PDF report. Messages to the patient
            and doctor come in a later stage.
          </p>
        </div>
      )}
    </div>
  );
}

function Previous({
  previous,
  timezone,
}: {
  previous: { value: string; flag: string | null; released_at: string | null } | null;
  timezone: string;
}) {
  if (!previous) return <span className="text-caption text-ink-muted">None</span>;
  return (
    <span className="inline-flex items-baseline gap-2">
      <span className="font-mono">{previous.value}</span>
      {previous.flag && previous.flag !== "N" && (
        <Flag flag={previous.flag as "H" | "L" | "CH" | "CL" | "ABN"} />
      )}
      {previous.released_at && (
        <span className="text-caption" title={formatDate(previous.released_at, timezone)}>
          {formatBenchTime(previous.released_at, timezone)}
        </span>
      )}
    </span>
  );
}

function SendBack({ lab, sheet }: { lab: string; sheet: Sheet }) {
  const sendBack = useSendBack(lab, sheet.sample_id);
  const [open, setOpen] = useState(false);
  const [comment, setComment] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    setError(null);
    if (comment.trim().length < 3) {
      setError("Say what to check or redo.");
      return;
    }
    try {
      await sendBack.mutateAsync(comment.trim());
      setOpen(false);
      setComment("");
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <>
      <Button variant="link" onClick={() => setOpen(true)}>
        Send back to the bench
      </Button>
      <Modal
        open={open}
        onOpenChange={setOpen}
        title={`Send ${sheet.barcode} back?`}
        description="The values stay. The scientist sees your note, checks or corrects them, and saves to send it back for verification."
      >
        <div className="flex flex-col gap-5">
          <Field
            label="Note for the bench"
            hint="Kept on the sample's timeline."
            error={error ?? undefined}
          >
            <Textarea
              rows={3}
              value={comment}
              onChange={(event) => setComment(event.target.value)}
            />
          </Field>
          <div className="flex items-center gap-6">
            <Button
              size="lg"
              pending={sendBack.isPending}
              pendingLabel="Sending…"
              onClick={() => void submit()}
            >
              Send back
            </Button>
            <Button variant="link" onClick={() => setOpen(false)}>
              Keep it here
            </Button>
          </div>
        </div>
      </Modal>
    </>
  );
}
