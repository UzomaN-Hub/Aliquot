import type { Metadata } from "next";

import { AlertsPage } from "@/features/alerts/components/alerts-page";

export const metadata: Metadata = { title: "Critical alerts" };

/** PAGES.md 10: critical alerts (FLOWS §6, decision 045). */
export default function CriticalAlertsPage() {
  return <AlertsPage />;
}
