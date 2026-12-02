import type { Metadata } from "next";
import { Suspense } from "react";

import { LabelSheet } from "@/features/requests/components/label-sheet";

export const metadata: Metadata = { title: "Labels" };

/** PAGES.md 17. One label per container; printed one per label (decision 033). */
export default function LabelsPage({ params }: PageProps<"/l/[lab]/requests/[id]/labels">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <LabelSheet id={id} />
      ))}
    </Suspense>
  );
}
