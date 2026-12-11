import type { Metadata } from "next";

import { StatementsPage } from "@/features/statements/components/statements-page";

export const metadata: Metadata = { title: "Lab statements" };

/** PAGES.md 33: the Manager's lab statements (decision 060). */
export default function StatementsRoute() {
  return <StatementsPage />;
}
