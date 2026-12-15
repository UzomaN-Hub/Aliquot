"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/choice";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { formatBenchTime } from "@/lib/format/dates";
import { sectionLabels } from "@/lib/format/labels";
import { useLiveUpdates, type LiveStatus } from "@/lib/realtime/use-live-updates";
import { useSessionStore } from "@/stores/session";

import { sampleKeys, useWorklist, type ListMode } from "../queries";
import type { Section, Worklist } from "../schemas";

/**
 * Section worklist (PAGES.md 20, FLOWS §4.2, decision 036). Received samples of one
 * section, STAT first, then the earliest due. A sample received at reception appears
 * here at once, on every scientist's screen, without a refresh.
 */
const copy = {
  bench: {
    count: (n: number) => `${n} waiting`,
    empty: "Worklist clear. New samples appear here when they're received.",
    live: "Live: new samples appear as they're received.",
    // Microbiology is staged work on its own workbench (decision 057).
    link: (lab: string, id: string, section: Section) =>
      `/l/${lab}/samples/${id}/${section === "microbiology" ? "micro" : "results"}`,
    action: "Enter results for",
  },
  verification: {
    count: (n: number) => `${n} to verify`,
    empty: "Nothing to verify. Samples appear here as their results are saved.",
    live: "Live: samples appear as their results are saved.",
    // Microbiology is reviewed on its workbench, where the Chief Scientist releases it.
    link: (lab: string, id: string, section: Section) =>
      `/l/${lab}/samples/${id}/${section === "microbiology" ? "micro" : "review"}`,
    action: "Review",
  },
} as const;

export function WorklistPage({ mode = "bench" }: { mode?: ListMode }) {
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

  const live = useLiveUpdates(lab, () => {
    void queryClient.invalidateQueries({ queryKey: sampleKeys.lists(lab) });
  });

  if (!section) {
    return (
      <EmptyState message="You aren't assigned to a section yet. Ask your lab manager to add you to one." />
    );
  }

  return (
    <SectionList
      lab={lab}
      mode={mode}
      section={section}
      timezone={timezone}
      live={live}
      switcher={
        mine.length > 1 && (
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
        )
      }
    />
  );
}

/** The design's one-line note under the count: live, or refreshing on a timer. */
function liveNote(live: LiveStatus, mode: ListMode): string {
  if (live === "live") return copy[mode].live;
  if (live === "polling") return "Live updates are paused. This list refreshes every 30 seconds.";
  return "";
}

function SectionList({
  lab,
  mode,
  section,
  timezone,
  live,
  switcher,
}: {
  lab: string;
  mode: ListMode;
  section: Section;
  timezone: string;
  live: LiveStatus;
  switcher: ReactNode;
}) {
  const worklist = useWorklist(lab, section, live === "live", mode);
  const now = useNow();
  const [search, setSearch] = useState("");
  const items = worklist.data?.items ?? [];
  const query = search.trim().toLowerCase();
  const shown = query
    ? items.filter(
        (item) =>
          item.barcode.toLowerCase().includes(query) ||
          item.patient_name.toLowerCase().includes(query),
      )
    : items;

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div className="flex flex-col gap-1">
          <p className="text-body text-ink-secondary">{sectionLabels[section]}</p>
          <h1 className="text-display font-medium">
            {worklist.isSuccess
              ? copy[mode].count(items.length)
              : mode === "bench"
                ? "Worklist"
                : "Verification"}
          </h1>
          <p className="min-h-5 text-caption text-ink-muted" aria-live="polite">
            {liveNote(live, mode)}
            {worklist.data?.truncated && " Showing the most urgent first."}
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-6">
          {switcher}
          <form role="search" onSubmit={(event) => event.preventDefault()} className="w-72">
            <Field label="Search lab no. or patient" hideLabel>
              <Input
                type="search"
                autoComplete="off"
                spellCheck={false}
                placeholder="Search lab no. or patient"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </Field>
          </form>
        </div>
      </div>

      {worklist.isPending && (
        <SkeletonGroup label="Loading the worklist">
          <div className="flex flex-col">
            {Array.from({ length: 8 }, (_, i) => (
              <div key={i} className="flex h-10 items-center gap-6 border-b border-hairline">
                <Skeleton className="h-4 w-36" />
                <Skeleton className="h-4 w-48" />
                <Skeleton className="h-4 w-32" />
                <Skeleton className="h-4 w-14" />
              </div>
            ))}
          </div>
        </SkeletonGroup>
      )}
      {worklist.isError && (
        <div className="flex flex-col items-start gap-3">
          <FormError message={worklist.error.message} />
          <Button variant="link" onClick={() => void worklist.refetch()}>
            Try again
          </Button>
        </div>
      )}
      {worklist.isSuccess && items.length === 0 && <EmptyState message={copy[mode].empty} />}
      {worklist.isSuccess && items.length > 0 && shown.length === 0 && (
        <EmptyState
          message={`No samples match “${search.trim()}”.`}
          action={
            <Button variant="link" onClick={() => setSearch("")}>
              Clear search
            </Button>
          }
        />
      )}
      {shown.length > 0 && (
        <table className="w-full table-fixed border-collapse text-left text-body">
          <colgroup>
            {/* Due is the widest when it must say STAT, a date and Overdue on one line. */}
            <col className="w-[19%]" />
            <col className="w-[24%]" />
            <col className="w-[19%]" />
            <col className="w-[13%]" />
            <col className="w-[25%]" />
          </colgroup>
          <thead>
            <tr className="border-b border-hairline text-caption text-ink-muted">
              <th scope="col" className="py-3 pr-6 font-normal">
                Lab no.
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
              <th scope="col" className="py-3 text-right font-normal">
                Due
              </th>
            </tr>
          </thead>
          <tbody className="stagger">
            {shown.map((item) => (
              <Row
                key={item.id}
                item={item}
                lab={lab}
                section={section}
                mode={mode}
                timezone={timezone}
                now={now}
              />
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}

/** One sample, one 40px line (design 02). Mono only for the lab number and times. */
function Row({
  item,
  lab,
  section,
  mode,
  timezone,
  now,
}: {
  item: Worklist["items"][number];
  lab: string;
  section: Section;
  mode: ListMode;
  timezone: string;
  now: number;
}) {
  const overdue = item.due_at !== null && new Date(item.due_at).getTime() < now;
  return (
    <tr
      aria-label={`Sample ${item.barcode}`}
      className="h-10 border-b border-hairline transition-colors hover:bg-hover"
    >
      <td className="truncate pr-6 font-mono">
        <Link
          href={copy[mode].link(lab, item.id, section)}
          aria-label={`${copy[mode].action} ${item.barcode}`}
          className="underline decoration-transparent underline-offset-4 hover:decoration-ink-faint focus-visible:decoration-ink"
        >
          {item.barcode}
        </Link>
      </td>
      <td className="truncate pr-6" title={item.sent_back ?? item.patient_name}>
        {item.sent_back && <span className="mr-2 font-semibold text-eosin-text">Sent back</span>}
        {item.patient_name}
      </td>
      <td className="truncate pr-6" title={item.tests.join(", ")}>
        {item.tests.join(", ")}
      </td>
      <td className="truncate pr-6 font-mono text-ink-secondary">
        {item.received_at ? formatBenchTime(item.received_at, timezone, new Date(now)) : ""}
      </td>
      <td className="truncate text-right">
        {item.is_stat && <span className="mr-2 font-semibold text-eosin-text">STAT</span>}
        <span className={overdue ? "font-mono font-semibold text-eosin-text" : "font-mono"}>
          {item.due_at ? formatBenchTime(item.due_at, timezone, new Date(now)) : ""}
        </span>
        {overdue && <span className="ml-2 font-semibold text-eosin-text">Overdue</span>}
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
