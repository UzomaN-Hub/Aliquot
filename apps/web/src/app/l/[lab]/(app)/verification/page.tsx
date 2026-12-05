import type { Metadata } from "next";
import { Suspense } from "react";

import { WorklistPage } from "@/features/samples/components/worklist";

export const metadata: Metadata = { title: "Verification" };

/** PAGES.md 24: the section's resulted samples, for its Chief Scientists (decision 038). */
export default function Verification() {
  return (
    <Suspense>
      <WorklistPage mode="verification" />
    </Suspense>
  );
}
