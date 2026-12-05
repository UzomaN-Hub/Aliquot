import type { Metadata } from "next";
import { Suspense } from "react";

import { ResultEntry } from "@/features/results/components/result-entry";

export const metadata: Metadata = { title: "Enter results" };

/** PAGES.md 21: result entry, Chemical Pathology (decision 037). */
export default function ResultsPage({ params }: PageProps<"/l/[lab]/samples/[id]/results">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <ResultEntry sampleId={id} />
      ))}
    </Suspense>
  );
}
