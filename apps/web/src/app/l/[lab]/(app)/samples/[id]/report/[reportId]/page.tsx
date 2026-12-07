import type { Metadata } from "next";
import { Suspense } from "react";

import { ReportViewer } from "@/features/delivery/components/report-viewer";

export const metadata: Metadata = { title: "Report" };

/**
 * A result report, shown inside the app (decisions 041, 042). `?request=<id>` means it
 * was opened from the request page (Front Desk printing), so "back" returns there.
 */
export default function ReportPage({
  params,
  searchParams,
}: PageProps<"/l/[lab]/samples/[id]/report/[reportId]">) {
  return (
    <Suspense>
      {Promise.all([params, searchParams]).then(([{ id, reportId }, query]) => (
        <ReportViewer
          sampleId={id}
          reportId={reportId}
          requestId={typeof query.request === "string" ? query.request : undefined}
        />
      ))}
    </Suspense>
  );
}
