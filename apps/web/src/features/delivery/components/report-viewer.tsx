"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { useSessionStore } from "@/stores/session";

import { useReportPdf, useSampleReports } from "../queries";

type Back = { href: string; label: string };

/**
 * One report, shown inside the app (decisions 041, 042). `reportId` may be "latest":
 * Front Desk opens the newest report from the request page to print it for a patient.
 * The PDF arrives as a Blob and is shown through a short-lived object URL, released when
 * you leave the page. The API records every opening in the audit log.
 */
export function ReportViewer({
  sampleId,
  reportId,
  requestId,
}: {
  sampleId: string;
  reportId: string;
  requestId?: string;
}) {
  const lab = useSessionStore((state) => state.session?.lab.slug ?? "");
  const back: Back = requestId
    ? { href: `/l/${lab}/requests/${requestId}`, label: "← Request" }
    : { href: `/l/${lab}/samples/${sampleId}/review`, label: "← Results" };
  const latest = useSampleReports(lab, sampleId, reportId === "latest");

  if (reportId !== "latest") return <OpenReport lab={lab} reportId={reportId} back={back} />;
  if (latest.isError) return <Failed back={back} message={latest.error.message} />;
  if (latest.isPending) return <Opening back={back} />;
  const newest = latest.data.items[0];
  if (!newest) {
    return (
      <Failed
        back={back}
        message={
          latest.data.pending
            ? "The report is still being made. Try again in a few seconds."
            : "There's no report for this sample yet."
        }
      />
    );
  }
  return <OpenReport lab={lab} reportId={newest.id} back={back} />;
}

function OpenReport({ lab, reportId, back }: { lab: string; reportId: string; back: Back }) {
  const pdf = useReportPdf(lab, reportId);
  if (pdf.isError) return <Failed back={back} message={pdf.error.message} />;
  if (!pdf.data) return <Opening back={back} />;
  return <PdfFrame blob={pdf.data} back={back} />;
}

function BackLink({ back }: { back: Back }) {
  return (
    <Link href={back.href} className="text-body text-ink-muted hover:text-ink">
      {back.label}
    </Link>
  );
}

function Failed({ back, message }: { back: Back; message: string }) {
  return (
    <div className="flex flex-col items-start gap-3">
      <BackLink back={back} />
      <h1 className="text-title font-medium">We can&apos;t open this report.</h1>
      <p className="text-body text-ink-secondary">{message}</p>
    </div>
  );
}

function Opening({ back }: { back: Back }) {
  return (
    <div className="flex flex-col gap-4">
      <BackLink back={back} />
      <SkeletonGroup label="Opening the report">
        <Skeleton className="h-[70vh] w-full max-w-4xl" />
      </SkeletonGroup>
    </div>
  );
}

function PdfFrame({ blob, back }: { blob: Blob; back: Back }) {
  // A short-lived address for the PDF in memory, released when you leave. Made inside
  // the effect so React's double mount in development can't release it early.
  const [url, setUrl] = useState<string | null>(null);
  const frame = useRef<HTMLIFrameElement>(null);
  useEffect(() => {
    const address = URL.createObjectURL(blob);
    const next = requestAnimationFrame(() => setUrl(address));
    return () => {
      cancelAnimationFrame(next);
      URL.revokeObjectURL(address);
    };
  }, [blob]);
  if (!url) return null;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-6">
        <BackLink back={back} />
        <Button onClick={() => frame.current?.contentWindow?.print()}>Print</Button>
        <a
          href={url}
          target="_blank"
          rel="noopener"
          className="text-body text-ink-muted underline underline-offset-4 hover:text-ink"
        >
          Open in a new tab
        </a>
      </div>
      <iframe
        ref={frame}
        title="Result report"
        src={url}
        className="h-[80vh] w-full max-w-4xl rounded-sm border border-hairline bg-surface"
      />
    </div>
  );
}
