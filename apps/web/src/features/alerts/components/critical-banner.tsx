"use client";

import Link from "next/link";

import { Banner } from "@/components/ui/banner";

import { useAlerts } from "../queries";

/**
 * Across every page, for Chief Scientists and the Manager: critical results that have
 * reached them and nobody has acknowledged yet (FLOWS §6, decision 045). It stays
 * until each one is acknowledged; there is no dismiss.
 */
export function CriticalBanner({ lab, enabled }: { lab: string; enabled: boolean }) {
  const alerts = useAlerts(lab, enabled);
  const count = alerts.data?.needs_you ?? 0;
  if (!enabled || count === 0) return null;
  return (
    <Banner
      severity="critical"
      action={
        <Link
          href={`/l/${lab}/alerts`}
          className="font-medium underline underline-offset-4 hover:no-underline"
        >
          Open alerts
        </Link>
      }
    >
      {count === 1
        ? "1 critical result is waiting to be acknowledged."
        : `${count} critical results are waiting to be acknowledged.`}
    </Banner>
  );
}
