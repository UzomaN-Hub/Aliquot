import type { Metadata } from "next";
import { Suspense } from "react";

import { ReportViewer } from "@/features/delivery/components/report-viewer";

export const metadata: Metadata = { title: "Report" };

/** A result report, shown inside the app (decision 041). */
export default function ReportPage({
  params,
}: PageProps<"/l/[lab]/samples/[id]/report/[reportId]">) {
  return (
    <Suspense>
      {params.then(({ id, reportId }) => (
        <ReportViewer sampleId={id} reportId={reportId} />
      ))}
    </Suspense>
  );
}
