import type { Metadata } from "next";

import { Reception } from "@/features/samples/components/reception";

export const metadata: Metadata = { title: "Reception" };

/** PAGES.md 19: scan, receive, reject (decision 035). */
export default function ReceptionPage() {
  return <Reception />;
}
