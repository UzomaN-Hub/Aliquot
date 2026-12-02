"use client";

import Link from "next/link";

import { Button } from "@/components/ui/button";
import { FormError } from "@/components/ui/form-error";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateTime } from "@/lib/format/dates";
import { formatKobo } from "@/lib/format/money";

import { usePatientRequests } from "../queries";
import { paymentLabels } from "../schemas";

/** A patient's requests on their profile (PAGES.md 14), newest first. */
export function RequestHistory({
  lab,
  patientId,
  canRequest,
  timezone,
}: {
  lab: string;
  patientId: string;
  canRequest: boolean;
  timezone: string;
}) {
  const requests = usePatientRequests(lab, patientId);
  const newRequest = `/l/${lab}/patients/${patientId}/new-request`;

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <h2 className="text-title font-medium">Requests</h2>
        {canRequest && (
          <Button asChild>
            <Link href={newRequest}>New request</Link>
          </Button>
        )}
      </div>
      {requests.isPending && <Skeleton className="h-24 w-full" />}
      {requests.isError && (
        <div className="flex flex-col items-start gap-2">
          <FormError message={requests.error.message} />
          <Button variant="link" onClick={() => void requests.refetch()}>
            Try again
          </Button>
        </div>
      )}
      {requests.isSuccess && requests.data.length === 0 && (
        <p className="border-y border-hairline py-10 text-body-lg text-ink-secondary">
          No requests yet.
        </p>
      )}
      {requests.isSuccess && requests.data.length > 0 && (
        <table className="w-full border-collapse text-left text-body">
          <thead>
            <tr className="border-b border-hairline text-caption text-ink-muted">
              <th scope="col" className="py-2 pr-6 font-normal">
                Lab no.
              </th>
              <th scope="col" className="py-2 pr-6 font-normal">
                Tests
              </th>
              <th scope="col" className="py-2 pr-6 font-normal">
                Payment
              </th>
              <th scope="col" className="py-2 text-right font-normal">
                Total
              </th>
            </tr>
          </thead>
          <tbody className="stagger">
            {requests.data.map((r) => (
              <tr key={r.id} className="border-b border-hairline transition-colors hover:bg-hover">
                <td className="py-2 pr-6">
                  <Link
                    href={`/l/${lab}/requests/${r.id}`}
                    className="font-mono font-medium underline decoration-transparent underline-offset-4 hover:decoration-ink-faint"
                  >
                    {r.lab_no}
                  </Link>
                  <span className="block text-caption text-ink-muted">
                    {formatDateTime(r.created_at, timezone)}
                    {r.priority === "stat" && " · STAT"}
                  </span>
                </td>
                <td className="pr-6">{r.items.map((i) => i.code).join(", ")}</td>
                <td
                  className={
                    r.payment_status === "awaiting" ? "pr-6 font-semibold text-eosin-text" : "pr-6"
                  }
                >
                  {paymentLabels[r.payment_status]}
                </td>
                <td className="text-right font-mono">{formatKobo(r.amount_kobo)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
