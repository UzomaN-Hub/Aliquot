import type { Metadata } from "next";
import { Suspense } from "react";

import { TestEditor } from "@/features/catalogue/components/test-editor";

export const metadata: Metadata = { title: "Test" };

/** PAGES.md 30. The id is runtime data (Cache Components): resolved behind Suspense. */
export default function TestPage({ params }: PageProps<"/l/[lab]/catalogue/[id]">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <TestEditor id={id} />
      ))}
    </Suspense>
  );
}
