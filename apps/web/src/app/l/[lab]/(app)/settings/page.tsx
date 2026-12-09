import type { Metadata } from "next";

import { LabSettingsPage } from "@/features/lab-settings/components/lab-settings";

export const metadata: Metadata = { title: "Settings" };

/** PAGES.md 32: branding and lab settings (decision 046). */
export default function SettingsPage() {
  return <LabSettingsPage />;
}
