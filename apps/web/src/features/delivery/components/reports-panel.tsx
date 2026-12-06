"use client";

import Link from "next/link";

import { formatDateTime } from "@/lib/format/dates";

import { useSampleReports } from "../queries";

const KIND = { final: "Final report", amended: "Amended report", preliminary: "Preliminary" };

/**
 * A released sample's reports (decision 041): newest first, each opened inside the app.
 * The worker makes the PDF a few seconds after release or amendment; until then this
 * says so and looks again every 5 seconds.
 */
export function ReportsPanel({
  lab,
  sampleId,
  timezone,
}: {
  lab: string;
  sampleId: string;
  timezone: string;
}) {
  const reports = useSampleReports(lab, sampleId, true);

  let body: React.ReactNode;
  if (reports.isPending) {
    body = <p className="text-body text-ink-muted">Looking for the report…</p>;
  } else if (reports.isError) {
    body = <p className="text-body text-ink-muted">We can&apos;t list the reports right now.</p>;
  } else {
    const { items, pending, failed } = reports.data;
    body = (
      <div className="flex flex-col gap-2">
        {pending && (
          <p className="text-body text-ink-muted" role="status">
            Making the report. It appears here in a few seconds.
          </p>
        )}
        {failed && (
          <p className="text-body text-eosin-text" role="alert">
            The report couldn&apos;t be made. Tell your Manager; the results themselves are safe.
          </p>
        )}
        {items.length === 0 && !pending && !failed && (
          <p className="text-body text-ink-muted">No report yet.</p>
        )}
        {items.length > 0 && (
          <ul className="flex flex-col divide-y divide-hairline border-y border-hairline">
            {items.map((report, index) => (
              <li key={report.id} className="flex items-baseline gap-6 py-2">
                <Link
                  href={`/l/${lab}/samples/${sampleId}/report/${report.id}`}
                  className="text-body font-medium text-ink underline underline-offset-4 hover:text-ink-secondary"
                >
                  {KIND[report.kind]}
                </Link>
                <span className="text-caption text-ink-muted">
                  Version {report.version} · {formatDateTime(report.generated_at, timezone)}
                  {index > 0 && " · replaced"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    );
  }

  return (
    <section
      aria-labelledby="reports-heading"
      className="flex flex-col gap-3 border-t border-hairline pt-6"
    >
      <h2 id="reports-heading" className="text-body font-semibold">
        Report
      </h2>
      {body}
    </section>
  );
}
