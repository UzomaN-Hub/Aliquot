import type { Metadata } from "next";

import { AddTest } from "@/features/catalogue/components/add-test";

export const metadata: Metadata = { title: "Add a test" };

/** Labs add their own tests (decision 032). Manager only (the API refuses others). */
export default function AddTestPage() {
  return <AddTest />;
}
