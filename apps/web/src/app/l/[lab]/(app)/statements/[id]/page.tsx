import type { Metadata } from "next";
import { Suspense } from "react";

import { StatementView } from "@/features/statements/components/statement-view";

export const metadata: Metadata = { title: "Lab statement", robots: { index: false } };

/** One statement, read on screen with a watermark (decision 060). */
export default function StatementRoute({ params }: PageProps<"/l/[lab]/statements/[id]">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <StatementView id={id} />
      ))}
    </Suspense>
  );
}
