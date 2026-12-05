import type { Metadata } from "next";
import { Suspense } from "react";

import { ReviewSheet } from "@/features/results/components/review-sheet";

export const metadata: Metadata = { title: "Review results" };

/** PAGES.md 25: result review and verify (decision 038). */
export default function ReviewPage({ params }: PageProps<"/l/[lab]/samples/[id]/review">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <ReviewSheet sampleId={id} />
      ))}
    </Suspense>
  );
}
