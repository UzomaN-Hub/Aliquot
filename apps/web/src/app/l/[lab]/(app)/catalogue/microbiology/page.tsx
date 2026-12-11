import type { Metadata } from "next";

import { MicroListsPage } from "@/features/micro/components/micro-lists";

export const metadata: Metadata = { title: "Organisms and antibiotics" };

/** PAGES.md 31: the lab's organisms, antibiotics and panels (decision 056). */
export default function MicroListsRoute() {
  return <MicroListsPage />;
}
