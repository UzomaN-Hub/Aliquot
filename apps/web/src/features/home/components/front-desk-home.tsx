"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import type { ReactNode } from "react";

import { EmptyState } from "@/components/ui/empty-state";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { PatientLinkAction } from "@/features/result-link/components/patient-link-action";
import { formatBenchTime } from "@/lib/format/dates";
import { sectionLabels } from "@/lib/format/labels";
import { formatKobo } from "@/lib/format/money";

import { homeKeys, useFrontDeskHome } from "../queries";

const linkClass =
  "text-body font-medium text-ink underline underline-offset-4 hover:text-ink-secondary";

/**
 * Front Desk's Home (PAGES 9, decision 053): the three questions of the front desk.
 * Whose results can I give out? Whose samples are still to be taken? Who still has to
 * pay? Each row opens the request, where everything else about it is done.
 */
export function FrontDeskHome({ lab, timezone }: { lab: string; timezone: string }) {
  const home = useFrontDeskHome(lab, true);
  const queryClient = useQueryClient();
  const refresh = () => void queryClient.invalidateQueries({ queryKey: homeKeys.frontDesk(lab) });

  if (home.isPending) {
    return (
      <SkeletonGroup label="Loading the front desk lists">
        <div className="flex flex-col gap-2">
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-14 w-full max-w-4xl" />
          ))}
        </div>
      </SkeletonGroup>
    );
  }
  if (home.isError) return <FormError message={home.error.message} />;
  const { ready, to_collect, to_pay, ready_days } = home.data;
  const request = (id: string) => `/l/${lab}/requests/${id}`;

  return (
    <div className="flex flex-col gap-12">
      <List
        id="ready"
        title={`Results ready to give out (${ready.length})`}
        hint={`Released in the last ${ready_days} days, newest first.`}
        empty="No released results in the last few days."
      >
        {ready.map((item) => (
          <Row
            key={item.sample_id}
            label={`${item.patient_name}, ${item.lab_no}`}
            who={item.patient_name}
            href={request(item.request_id)}
            what={`${item.lab_no} · ${sectionLabels[item.section]} · ${item.tests.join(", ")}`}
            when={`Released ${formatBenchTime(item.released_at, timezone)}`}
          >
            <Link
              href={`/l/${lab}/samples/${item.sample_id}/report/latest?request=${item.request_id}`}
              className={linkClass}
            >
              Print report
            </Link>
            {item.has_phone ? (
              <span className="flex flex-col items-start">
                <PatientLinkAction
                  lab={lab}
                  sampleId={item.sample_id}
                  barcode={item.barcode}
                  timezone={timezone}
                  onMade={refresh}
                />
                {item.link_made_at && (
                  <span className="text-caption text-ink-muted">
                    Link made {formatBenchTime(item.link_made_at, timezone)}
                  </span>
                )}
              </span>
            ) : (
              <span className="text-caption text-ink-muted">No phone: add one for a link</span>
            )}
          </Row>
        ))}
      </List>

      <List
        id="collect"
        title={`Samples to collect (${to_collect.length})`}
        hint="Requested but not yet taken from the patient, oldest first."
        empty="Every requested sample has been collected."
      >
        {to_collect.map((item) => (
          <Row
            key={item.sample_id}
            label={`${item.patient_name}, ${item.barcode}`}
            who={item.patient_name}
            href={request(item.request_id)}
            what={`${item.barcode} · ${sectionLabels[item.section]} · ${item.tests.join(", ")}`}
            when={`Requested ${formatBenchTime(item.since, timezone)}`}
          />
        ))}
      </List>

      <List
        id="pay"
        title={`Waiting for payment (${to_pay.length})`}
        hint="Not paid, and not allowed to pay later. Oldest first."
        empty="Every request is paid or allowed to pay later."
      >
        {to_pay.map((item) => (
          <Row
            key={item.request_id}
            label={`${item.patient_name}, ${item.lab_no}`}
            who={item.patient_name}
            href={request(item.request_id)}
            what={`${item.lab_no} · ${formatKobo(item.amount_kobo)}`}
            when={`Requested ${formatBenchTime(item.since, timezone)}`}
          />
        ))}
      </List>
    </div>
  );
}

function List({
  id,
  title,
  hint,
  empty,
  children,
}: {
  id: string;
  title: string;
  hint: string;
  empty: string;
  children: ReactNode[];
}) {
  return (
    <section aria-labelledby={`${id}-heading`} className="flex flex-col gap-3">
      <div className="flex flex-col gap-1">
        <h2 id={`${id}-heading`} className="text-body-lg font-semibold">
          {title}
        </h2>
        <p className="text-caption text-ink-muted">{hint}</p>
      </div>
      {children.length === 0 ? (
        <EmptyState message={empty} />
      ) : (
        <ul className="flex max-w-4xl flex-col divide-y divide-hairline border-y border-hairline">
          {children}
        </ul>
      )}
    </section>
  );
}

function Row({
  label,
  who,
  href,
  what,
  when,
  children,
}: {
  label: string;
  who: string;
  href: string;
  what: string;
  when: string;
  children?: ReactNode;
}) {
  return (
    <li aria-label={label} className="flex flex-wrap items-start gap-x-8 gap-y-2 py-4">
      <div className="flex min-w-64 flex-1 flex-col">
        <Link href={href} className={linkClass}>
          {who}
        </Link>
        <span className="font-mono text-caption text-ink-secondary">{what}</span>
      </div>
      <span className="min-w-36 text-caption text-ink-muted">{when}</span>
      {children && <div className="flex flex-wrap items-start gap-x-6 gap-y-2">{children}</div>}
    </li>
  );
}
