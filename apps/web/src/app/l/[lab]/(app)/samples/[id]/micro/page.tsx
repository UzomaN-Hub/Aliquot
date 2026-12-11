import type { Metadata } from "next";
import { Suspense } from "react";

import { Workbench } from "@/features/micro/components/workbench";

export const metadata: Metadata = { title: "Microbiology workbench" };

/** PAGES.md 23: the microbiology workbench (decision 057). */
export default function MicroWorkbenchPage({ params }: PageProps<"/l/[lab]/samples/[id]/micro">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <Workbench sampleId={id} />
      ))}
    </Suspense>
  );
}
