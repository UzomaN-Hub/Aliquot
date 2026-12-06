"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { useSessionStore } from "@/stores/session";

import { useReportPdf } from "../queries";

/**
 * One report, shown inside the app (decision 041). The PDF arrives as a Blob and is
 * shown through a short-lived object URL, released when you leave the page. The API
 * records every opening in the audit log.
 */
export function ReportViewer({ sampleId, reportId }: { sampleId: string; reportId: string }) {
  const lab = useSessionStore((state) => state.session?.lab.slug ?? "");
  const pdf = useReportPdf(lab, reportId);

  const back = (
    <Link
      href={`/l/${lab}/samples/${sampleId}/review`}
      className="text-body text-ink-muted hover:text-ink"
    >
      ← Results
    </Link>
  );

  if (pdf.isError) {
    return (
      <div className="flex flex-col items-start gap-3">
        {back}
        <h1 className="text-title font-medium">We can&apos;t open this report.</h1>
        <p className="text-body text-ink-secondary">{pdf.error.message}</p>
      </div>
    );
  }
  if (!pdf.data) {
    return (
      <div className="flex flex-col gap-4">
        {back}
        <SkeletonGroup label="Opening the report">
          <Skeleton className="h-[70vh] w-full max-w-4xl" />
        </SkeletonGroup>
      </div>
    );
  }
  return <PdfFrame blob={pdf.data} back={back} />;
}

function PdfFrame({ blob, back }: { blob: Blob; back: React.ReactNode }) {
  // A short-lived address for the PDF in memory, released when you leave. Made inside
  // the effect so React's double mount in development can't release it early.
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    const address = URL.createObjectURL(blob);
    const frame = requestAnimationFrame(() => setUrl(address));
    return () => {
      cancelAnimationFrame(frame);
      URL.revokeObjectURL(address);
    };
  }, [blob]);
  if (!url) return null;
  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-baseline gap-6">
        {back}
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
        title="Result report"
        src={url}
        className="h-[80vh] w-full max-w-4xl rounded-sm border border-hairline bg-surface"
      />
    </div>
  );
}
