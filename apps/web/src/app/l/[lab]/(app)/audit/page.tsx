import type { Metadata } from "next";

import { AuditLog } from "@/features/audit/components/audit-log";

export const metadata: Metadata = { title: "Audit log" };

/** PAGES.md 34: the audit log (decision 044). */
export default function AuditPage() {
  return <AuditLog />;
}
