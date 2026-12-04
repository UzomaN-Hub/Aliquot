"use client";

import { useQueryClient } from "@tanstack/react-query";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/choice";
import { EmptyState } from "@/components/ui/empty-state";
import { Field } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { formatDateTime } from "@/lib/format/dates";
import { sectionLabels } from "@/lib/format/labels";
import { formatAge, labToday } from "@/lib/format/patients";
import { useLiveUpdates } from "@/lib/realtime/use-live-updates";
import { useSessionStore } from "@/stores/session";

import { sampleKeys, useWorklist } from "../queries";
import type { Section, Worklist } from "../schemas";

/**
 * Section worklist (PAGES.md 20, FLOWS §4.2, decision 036). Received samples of one
 * section, STAT first, then the earliest due. A sample received at reception appears
 * here at once, on every scientist's screen, without a refresh.
 */
export function WorklistPage() {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const mine = (session?.user.sections ?? []) as Section[];
  const params = useSearchParams();
  const router = useRouter();
  const pathname = usePathname();
  const asked = params.get("section") as Section | null;
  const section = asked && mine.includes(asked) ? asked : mine[0];
  const queryClient = useQueryClient();

  const live = useLiveUpdates(lab, (change) => {
    void queryClient.invalidateQueries({
      queryKey: sampleKeys.worklist(lab, change.section as Section),
    });
  });

  if (!section) {
    return (
      <EmptyState message="You aren't assigned to a section yet. Ask your lab manager to add you to one." />
    );
  }

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div className="flex flex-col gap-1">
          <h1 className="text-display font-medium">{sectionLabels[section]}</h1>
          <p className="text-body text-ink-secondary" aria-live="polite">
            {live === "live"
              ? "Worklist, live: new samples appear as they're received."
              : live === "connecting"
                ? "Worklist."
                : "Worklist. Live updates are paused; this list refreshes every 30 seconds."}
          </p>
        </div>
        {mine.length > 1 && (
          <Field label="Section" className="w-64">
            <Select
              value={section}
              onChange={(event) =>
                router.replace(`${pathname}?section=${event.target.value}`, { scroll: false })
              }
            >
              {mine.map((value) => (
                <option key={value} value={value}>
                  {sectionLabels[value]}
                </option>
              ))}
            </Select>
          </Field>
        )}
      </div>
      <SectionList lab={lab} section={section} timezone={timezone} live={live === "live"} />
    </div>
  );
}

function SectionList({
  lab,
  section,
  timezone,
  live,
}: {
  lab: string;
  section: Section;
  timezone: string;
  live: boolean;
}) {
  const worklist = useWorklist(lab, section, live);
  const now = useNow();

  if (worklist.isPending) {
    return (
      <SkeletonGroup label="Loading the worklist">
        <div className="flex flex-col">
          {Array.from({ length: 5 }, (_, i) => (
            <div key={i} className="flex h-12 items-center gap-6 border-b border-hairline">
              <Skeleton className="h-4 w-32" />
              <Skeleton className="h-4 w-48" />
              <Skeleton className="h-4 w-24" />
            </div>
          ))}
        </div>
      </SkeletonGroup>
    );
  }
  if (worklist.isError) {
    return (
      <div className="flex flex-col items-start gap-3">
        <FormError message={worklist.error.message} />
        <Button variant="link" onClick={() => void worklist.refetch()}>
          Try again
        </Button>
      </div>
    );
  }
  const items = worklist.data.items;
  if (items.length === 0) {
    return (
      <EmptyState message="Nothing waiting. Samples appear here the moment reception receives them." />
    );
  }
  return (
    <div className="flex flex-col gap-3">
      <p className="text-body text-ink-secondary">
        <span className="font-mono text-figure text-ink">{items.length}</span>{" "}
        {items.length === 1 ? "sample" : "samples"} on the bench
        {worklist.data.truncated && ", showing the most urgent first"}
      </p>
      <table className="w-full border-collapse text-left text-body">
        <thead>
          <tr className="border-b border-hairline text-caption text-ink-muted">
            <th scope="col" className="py-3 pr-6 font-normal">
              Barcode
            </th>
            <th scope="col" className="py-3 pr-6 font-normal">
              Patient
            </th>
            <th scope="col" className="py-3 pr-6 font-normal">
              Tests
            </th>
            <th scope="col" className="py-3 pr-6 font-normal">
              Received
            </th>
            <th scope="col" className="py-3 font-normal">
              Due
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <Row key={item.id} item={item} timezone={timezone} now={now} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Row({
  item,
  timezone,
  now,
}: {
  item: Worklist["items"][number];
  timezone: string;
  now: number;
}) {
  const overdue = item.due_at !== null && new Date(item.due_at).getTime() < now;
  return (
    <tr
      aria-label={`Sample ${item.barcode}`}
      className="h-14 animate-rise border-b border-hairline align-middle"
    >
      <td className="pr-6">
        <span className="font-mono">{item.barcode}</span>
        {item.is_stat && (
          <span className="ml-3 text-caption font-semibold text-eosin-text">STAT</span>
        )}
      </td>
      <td className="pr-6">
        <span className="font-medium">{item.patient_name}</span>
        <span className="block text-caption text-ink-secondary">
          {item.sex === "F" ? "F" : "M"}, {formatAge(item.date_of_birth, labToday(timezone))}
          {item.dob_estimated && " (est.)"} · {item.lab_no}
        </span>
      </td>
      <td className="pr-6">
        {item.tests.join(", ")}
        <span className="block text-caption text-ink-secondary">{item.specimen_name}</span>
      </td>
      <td className="pr-6 text-ink-secondary">
        {item.received_at ? formatDateTime(item.received_at, timezone) : ""}
      </td>
      <td className={overdue ? "font-semibold text-eosin-text" : undefined}>
        {item.due_at ? formatDateTime(item.due_at, timezone) : ""}
        {overdue && <span className="block text-caption">Overdue</span>}
      </td>
    </tr>
  );
}

/** The time, every half minute: overdue rows turn over without a refetch. */
function useNow(): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30_000);
    return () => clearInterval(timer);
  }, []);
  return now;
}
