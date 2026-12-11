import type { Metadata } from "next";

import { LandingEditor } from "@/features/lab-settings/components/landing-editor";

export const metadata: Metadata = { title: "Landing page" };

/** The lab's public landing page, written by the Manager (decision 055). */
export default function LandingSettingsPage() {
  return <LandingEditor />;
}
