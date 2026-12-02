import type { Metadata } from "next";

import { CatalogueList } from "@/features/catalogue/components/catalogue-list";

export const metadata: Metadata = { title: "Test catalogue" };

/** PAGES.md 29. Everyone may read; only a Manager edits (enforced by the API). */
export default function CataloguePage() {
  return <CatalogueList />;
}
