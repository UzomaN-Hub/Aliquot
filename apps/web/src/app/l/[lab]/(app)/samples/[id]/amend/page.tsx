import type { Metadata } from "next";
import { Suspense } from "react";

import { ResultEntry } from "@/features/results/components/result-entry";

export const metadata: Metadata = { title: "Amend results" };

/** PAGES.md 26: amend a released result, with a reason (decision 039). */
export default function AmendPage({ params }: PageProps<"/l/[lab]/samples/[id]/amend">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <ResultEntry sampleId={id} mode="amend" />
      ))}
    </Suspense>
  );
}
