"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatDate, formatDateTime } from "@/lib/format/dates";
import { sectionLabels } from "@/lib/format/labels";
import { useSessionStore } from "@/stores/session";

import { downloadStatement } from "../api";
import { useStatement } from "../queries";
import { codeField, type StatementData } from "../schemas";

/**
 * One statement, read on screen (decision 060). A watermark with the reader's name and
 * the time runs behind it: the screen can't stop a photo or screenshot, but it says
 * whose it was. Download asks for the code again and a reason.
 */
export function StatementView({ id }: { id: string }) {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const statement = useStatement(lab, id);
  const [downloading, setDownloading] = useState(false);

  if (statement.isPending) {
    return (
      <SkeletonGroup label="Loading the statement">
        <Skeleton className="h-64 w-full max-w-5xl" />
      </SkeletonGroup>
    );
  }
  if (statement.isError) return <FormError message={statement.error.message} />;
  const s = statement.data;
  const stamp = `${s.viewer} · ${formatDateTime(s.viewed_at, timezone)} · confidential`;

  return (
    <div className="relative isolate flex max-w-5xl flex-col gap-8">
      {s.data && <Watermark text={stamp} />}
      <header className="flex flex-col gap-2">
        <Link href={`/l/${lab}/statements`} className="text-body text-ink-secondary hover:text-ink">
          ← Lab statements
        </Link>
        <h1 className="text-title font-medium">
          Lab statement: {formatDate(s.period_from, timezone)} to{" "}
          {formatDate(s.period_to, timezone)}
        </h1>
        <p className="text-body text-ink-secondary">
          {s.sections.map((x) => sectionLabels[x]).join(", ")} ·{" "}
          {s.kind === "detailed" ? "Detailed (with patients)" : "Summary"} · asked by{" "}
          {s.requested_by}, {formatDateTime(s.requested_at, timezone)}
        </p>
      </header>

      {!s.data ? (
        <p role="status" className="text-body text-ink-secondary">
          Still being made. This page looks again by itself.
        </p>
      ) : (
        <>
          <Body data={s.data} timezone={timezone} />
          <div>
            <Button variant="link" onClick={() => setDownloading(true)}>
              Download as PDF
            </Button>
          </div>
          <DownloadDialog lab={lab} id={s.id} open={downloading} onOpenChange={setDownloading} />
        </>
      )}
    </div>
  );
}

/** Repeated, faint, behind the text; never stops reading or selecting. */
function Watermark({ text }: { text: string }) {
  return (
    <div
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 -z-10 flex select-none flex-col justify-around overflow-hidden"
    >
      {Array.from({ length: 8 }, (_, i) => (
        <p
          key={i}
          className="-rotate-12 whitespace-nowrap font-serif text-figure text-ink-faint/40"
        >
          {text} · {text}
        </p>
      ))}
    </div>
  );
}

function Body({ data, timezone }: { data: StatementData; timezone: string }) {
  const t = data.totals;
  const totals: [string, number][] = [
    ["Patients", t.patients],
    ["Requests", t.requests],
    ["Samples received", t.received],
    ["Rejected", t.rejected],
    ["Released", t.released],
    ["Tests released", t.tests_released],
    ["Critical results", t.criticals],
  ];
  return (
    <>
      <dl aria-label="Totals" className="flex flex-wrap gap-x-10 gap-y-4">
        {totals.map(([name, value]) => (
          <div key={name} className="flex flex-col-reverse">
            <dt className="text-caption text-ink-muted">{name}</dt>
            <dd className="font-mono text-figure font-medium">{value}</dd>
          </div>
        ))}
      </dl>

      {data.sections.map((s) => (
        <section
          key={s.section}
          aria-label={s.name}
          className="flex flex-col gap-2 border-t border-hairline pt-4"
        >
          <h2 className="text-body-lg font-semibold">{s.name}</h2>
          <p className="text-body">
            Received {s.received} · rejected {s.rejected} · released {s.released}
            {s.median_turnaround_hours !== null &&
              ` · median turnaround ${s.median_turnaround_hours} h (received to released)`}
          </p>
          {s.rejections.length > 0 && (
            <p className="text-body text-ink-secondary">
              Rejections: {s.rejections.map((r) => `${r.reason} ${r.count}`).join(", ")}
            </p>
          )}
          {s.tests.length > 0 && (
            <p className="text-body text-ink-secondary">
              Tests released:{" "}
              <span className="font-mono">
                {s.tests.map((x) => `${x.code} ${x.count}`).join(", ")}
              </span>
            </p>
          )}
          {s.criticals.length > 0 && (
            <p className="text-body text-ink-secondary">
              Critical results:{" "}
              <span className="font-mono">
                {s.criticals.map((c) => `${c.parameter} ${c.count}`).join(", ")}
              </span>{" "}
              ({s.criticals_acknowledged} acknowledged)
            </p>
          )}
        </section>
      ))}

      {data.lines && data.lines.length > 0 && (
        <section aria-label="Samples" className="flex flex-col gap-2 border-t border-hairline pt-4">
          <h2 className="text-body-lg font-semibold">Samples ({data.lines.length})</h2>
          <div className="overflow-x-auto">
            <table className="w-full text-caption">
              <thead>
                <tr className="border-b border-hairline text-left text-ink-muted">
                  {[
                    "When",
                    "Lab no.",
                    "Sample",
                    "Patient",
                    "Sex · age",
                    "Tests",
                    "Clinical details",
                    "Outcome",
                  ].map((h) => (
                    <th key={h} className="py-1.5 pr-4 font-normal">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.lines.map((l) => (
                  <tr key={l.barcode} className="border-b border-hairline align-top">
                    <td className="py-1.5 pr-4 whitespace-nowrap">
                      {l.at ? formatDateTime(l.at, timezone) : "—"}
                    </td>
                    <td className="py-1.5 pr-4 font-mono">{l.lab_no}</td>
                    <td className="py-1.5 pr-4 font-mono">{l.barcode}</td>
                    <td className="py-1.5 pr-4">{l.patient}</td>
                    <td className="py-1.5 pr-4">
                      {l.sex} · {l.age}
                    </td>
                    <td className="py-1.5 pr-4 font-mono">{l.tests.join(", ")}</td>
                    <td className="py-1.5 pr-4">{l.clinical_details ?? ""}</td>
                    <td className="py-1.5 pr-4">
                      {l.outcome}
                      {l.criticals.length > 0 && (
                        <span className="font-semibold text-eosin-text">
                          {" "}
                          Critical: {l.criticals.join(", ")}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </>
  );
}

function DownloadDialog({
  lab,
  id,
  open,
  onOpenChange,
}: {
  lab: string;
  id: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const [code, setCode] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function download() {
    setError(null);
    const checked = codeField.safeParse(code);
    if (!checked.success) return setError(checked.error.issues[0]?.message ?? "Check the code.");
    if (reason.trim().length < 10)
      return setError("Say why it's leaving the system (10 characters or more).");
    setPending(true);
    try {
      const { blob, name } = await downloadStatement(lab, id, checked.data, reason.trim());
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = name;
      link.click();
      URL.revokeObjectURL(url);
      setCode("");
      setReason("");
      onOpenChange(false);
    } catch (failure) {
      setError(toApiError(failure).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      title="Download the statement"
      description="Patient data leaves the system only with a recorded reason. Your code and reason are kept in the audit log."
    >
      <div className="flex flex-col gap-4">
        <FormError message={error} />
        <Field label="Reason" hint="e.g. Requested by the regulator's inspection on 12 Dec.">
          <Textarea
            rows={3}
            maxLength={500}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </Field>
        <Field label="Authenticator code" className="max-w-xs">
          <Input
            mono
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            value={code}
            onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
          />
        </Field>
        <div>
          <Button
            size="lg"
            pending={pending}
            pendingLabel="Downloading…"
            onClick={() => void download()}
          >
            Download PDF
          </Button>
        </div>
      </div>
    </Modal>
  );
}
