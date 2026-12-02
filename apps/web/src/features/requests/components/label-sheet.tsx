"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatDate } from "@/lib/format/dates";
import { formatAge, labToday } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import { markLabelsPrinted } from "../api";
import { newIdempotencyKey, useLabels } from "../queries";
import type { Labels } from "../schemas";

/**
 * Label print (PAGES.md 17, FLOWS §3.4, decision 033). Each label is drawn at its real
 * size (50 × 25 mm, the common lab label). Printing hides everything else and puts one
 * label on each label-sized page, so a label printer prints them in a row.
 */
export function LabelSheet({ id }: { id: string }) {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const labels = useLabels(lab, id);
  const canPrint = session?.user.roles.includes("front_desk") ?? false;
  const [error, setError] = useState<string | null>(null);
  const [printing, setPrinting] = useState(false);

  async function print() {
    setError(null);
    setPrinting(true);
    try {
      await markLabelsPrinted(lab, id, newIdempotencyKey()); // the audit trail first
      window.print();
    } catch (failure) {
      setError(toApiError(failure).message);
    } finally {
      setPrinting(false);
    }
  }

  const back = (
    <Link href={`/l/${lab}/requests/${id}`} className="text-body text-ink-muted hover:text-ink">
      ← Request
    </Link>
  );

  if (labels.isPending) {
    return (
      <SkeletonGroup label="Loading labels">
        <div className="flex flex-col gap-4">
          <Skeleton className="h-10 w-64" />
          <Skeleton className="h-[25mm] w-[50mm]" />
        </div>
      </SkeletonGroup>
    );
  }
  if (labels.isError) {
    const apiError = toApiError(labels.error);
    return (
      <div className="flex flex-col items-start gap-3">
        {back}
        <h1 className="text-title font-medium">
          {apiError.code === "not_paid"
            ? "Labels aren't ready yet."
            : "We can't load the labels right now."}
        </h1>
        <p className="text-body-lg text-ink-secondary">{apiError.message}</p>
        {apiError.code !== "not_paid" && (
          <Button variant="link" onClick={() => void labels.refetch()}>
            Try again
          </Button>
        )}
      </div>
    );
  }

  const data = labels.data;
  return (
    <div className="flex flex-col gap-8">
      {/* A label printer takes one 50 × 25 mm page per label. */}
      <style>{"@media print { @page { size: 50mm 25mm; margin: 0; } }"}</style>
      <div className="flex flex-col gap-2 print:hidden">
        {back}
        <h1 className="text-display font-medium">
          {data.labels.length} {data.labels.length === 1 ? "label" : "labels"}
        </h1>
        <p className="text-body text-ink-secondary">
          One for each container. Stick each on its tube before the sample leaves the patient.
        </p>
      </div>
      <FormError message={error} />
      {canPrint && (
        <div className="print:hidden">
          <Button
            size="lg"
            pending={printing}
            pendingLabel="Preparing…"
            onClick={() => void print()}
          >
            Print labels
          </Button>
        </div>
      )}
      <ul className="flex flex-wrap gap-6 print:block">
        {data.labels.map((label) => (
          <li key={label.barcode} className="print:break-after-page">
            <Label data={data} label={label} timezone={timezone} />
          </li>
        ))}
      </ul>
    </div>
  );
}

function Label({
  data,
  label,
  timezone,
}: {
  data: Labels;
  label: Labels["labels"][number];
  timezone: string;
}) {
  const age = formatAge(data.date_of_birth, labToday(timezone));
  return (
    <figure
      aria-label={`Label ${label.barcode}`}
      className="flex h-[25mm] w-[50mm] flex-col justify-between overflow-hidden rounded-control border border-ink-faint bg-surface-raised px-[2mm] py-[1.5mm] text-ink print:rounded-none print:border-0"
    >
      <div className="flex items-baseline justify-between gap-1 text-[7pt] leading-tight font-semibold">
        <span className="truncate">{data.patient_name}</span>
        {data.priority === "stat" && <span className="shrink-0">STAT</span>}
      </div>
      <div className="text-[6pt] leading-tight">
        {data.sex}, {age}
        {data.dob_estimated && " (est.)"} · {formatDate(data.created_at, timezone)}
      </div>
      {/* Our API's Code 128 as an SVG data URI (checked by the schema); never injected. */}
      {/* eslint-disable-next-line @next/next/no-img-element -- data: SVG, nothing for next/image to do */}
      <img src={label.barcode_image} alt="" className="h-[8mm] w-full object-fill" />
      <div className="flex items-baseline justify-between gap-1 text-[6.5pt] leading-tight">
        <span className="font-mono font-semibold">{label.barcode}</span>
        <span className="truncate">{label.tests.join(" ")}</span>
      </div>
    </figure>
  );
}
