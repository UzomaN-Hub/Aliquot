import type { Metadata } from "next";
import { Suspense } from "react";

import { WorklistPage } from "@/features/samples/components/worklist";

export const metadata: Metadata = { title: "Worklist" };

/** PAGES.md 20: the section's received samples, live (decision 036). */
export default function Worklist() {
  return (
    <Suspense>
      <WorklistPage />
    </Suspense>
  );
}
