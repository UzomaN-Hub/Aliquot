"use client";

import { Fragment, useState } from "react";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/choice";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { useStaff } from "@/features/staff/queries";
import { formatDateTime } from "@/lib/format/dates";
import { useSessionStore } from "@/stores/session";

import { useAuditLog } from "../queries";
import { areaLabels, type AuditArea, type AuditFilters, type AuditItem } from "../schemas";

const EMPTY: AuditFilters = { area: "", date_from: "", date_to: "", person: "", barcode: "" };
const BENCH_AREAS: AuditArea[] = ["results", "samples"];

/**
 * The audit log (PAGES 34, decision 044): who did what, newest first, in plain words.
 * The Manager sees the whole lab; a Chief Scientist sees results and samples of their
 * own sections. Read-only: history can't be changed, here or anywhere.
 */
export function AuditLog() {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const manager = session?.user.roles.includes("manager") ?? false;
  const [draft, setDraft] = useState<AuditFilters>(EMPTY);
  const [filters, setFilters] = useState<AuditFilters>(EMPTY);
  const log = useAuditLog(lab, filters);
  const areas = manager ? (Object.keys(areaLabels) as AuditArea[]) : BENCH_AREAS;

  const items = log.data?.pages.flatMap((page) => page.items) ?? [];
  const filtered = Object.values(filters).some(Boolean);

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="text-title font-medium">Audit log</h1>
        <p className="max-w-2xl text-body text-ink-secondary">
          Every change in the lab, who made it and when. Nothing here can be edited or deleted.
          {!manager && " You see results and samples of your own sections."}
        </p>
      </header>

      <form
        className="flex flex-wrap items-end gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          setFilters({ ...draft, barcode: draft.barcode.trim().toUpperCase() });
        }}
      >
        <Field label="Area" className="w-52">
          <Select
            value={draft.area}
            onChange={(e) => setDraft({ ...draft, area: e.target.value as AuditArea | "" })}
          >
            <option value="">{manager ? "Everything" : "Results and samples"}</option>
            {areas.map((area) => (
              <option key={area} value={area}>
                {areaLabels[area]}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="From" className="w-40">
          <Input
            type="date"
            value={draft.date_from}
            onChange={(e) => setDraft({ ...draft, date_from: e.target.value })}
          />
        </Field>
        <Field label="To" className="w-40">
          <Input
            type="date"
            value={draft.date_to}
            onChange={(e) => setDraft({ ...draft, date_to: e.target.value })}
          />
        </Field>
        {manager && <PersonFilter lab={lab} draft={draft} setDraft={setDraft} />}
        <Field label="Sample barcode" className="w-48">
          <Input
            mono
            value={draft.barcode}
            placeholder="e.g. 261206-0001-CP1"
            onChange={(e) => setDraft({ ...draft, barcode: e.target.value })}
          />
        </Field>
        <Button type="submit">Show</Button>
        {filtered && (
          <Button
            type="button"
            variant="link"
            onClick={() => {
              setDraft(EMPTY);
              setFilters(EMPTY);
            }}
          >
            Clear filters
          </Button>
        )}
      </form>

      {log.isPending ? (
        <SkeletonGroup label="Loading the audit log">
          <div className="flex flex-col gap-2">
            {Array.from({ length: 8 }, (_, i) => (
              <Skeleton key={i} className="h-10 w-full" />
            ))}
          </div>
        </SkeletonGroup>
      ) : log.isError ? (
        <FormError message={log.error.message} />
      ) : items.length === 0 ? (
        <EmptyState
          message={filtered ? "Nothing matches these filters." : "Nothing has been recorded yet."}
        />
      ) : (
        <AuditTable items={items} timezone={timezone} />
      )}

      {log.hasNextPage && (
        <div>
          <Button
            variant="link"
            pending={log.isFetchingNextPage}
            pendingLabel="Loading…"
            onClick={() => void log.fetchNextPage()}
          >
            Load more
          </Button>
        </div>
      )}
    </div>
  );
}

function PersonFilter({
  lab,
  draft,
  setDraft,
}: {
  lab: string;
  draft: AuditFilters;
  setDraft: (next: AuditFilters) => void;
}) {
  const staff = useStaff(lab);
  return (
    <Field label="Person" className="w-56">
      <Select value={draft.person} onChange={(e) => setDraft({ ...draft, person: e.target.value })}>
        <option value="">Anyone</option>
        {(staff.data ?? []).map((person) => (
          <option key={person.id} value={person.id}>
            {person.full_name}
          </option>
        ))}
      </Select>
    </Field>
  );
}

function AuditTable({ items, timezone }: { items: AuditItem[]; timezone: string }) {
  const [open, setOpen] = useState<string | null>(null);
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[760px] border-collapse text-left text-body">
        <thead>
          <tr className="border-b border-hairline text-caption text-ink-muted">
            <th scope="col" className="py-3 pr-6 font-normal">
              When
            </th>
            <th scope="col" className="py-3 pr-6 font-normal">
              Who
            </th>
            <th scope="col" className="py-3 pr-6 font-normal">
              What happened
            </th>
            <th scope="col" className="py-3 pr-6 font-normal">
              Item
            </th>
            <th scope="col" className="py-3 text-right font-normal">
              <span className="sr-only">Details</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <Fragment key={item.id}>
              <tr className="border-b border-hairline">
                <td className="py-2.5 pr-6 whitespace-nowrap text-ink-secondary">
                  {formatDateTime(item.at, timezone)}
                </td>
                <td className="py-2.5 pr-6">{item.who}</td>
                <td className="py-2.5 pr-6">{item.what}</td>
                <td className="py-2.5 pr-6 font-mono">{item.item ?? ""}</td>
                <td className="py-2.5 text-right">
                  {(item.after || item.before) && (
                    <Button
                      variant="link"
                      aria-expanded={open === item.id}
                      onClick={() => setOpen(open === item.id ? null : item.id)}
                    >
                      {open === item.id ? "Hide" : "Details"}
                    </Button>
                  )}
                </td>
              </tr>
              {open === item.id && (
                <tr className="border-b border-hairline bg-surface-raised">
                  <td colSpan={5} className="px-4 py-3">
                    <Details item={item} />
                  </td>
                </tr>
              )}
            </Fragment>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Details({ item }: { item: AuditItem }) {
  return (
    <div className="grid gap-4 text-caption sm:grid-cols-2">
      {item.before && <Block title="Before" data={item.before} />}
      {item.after && <Block title={item.before ? "After" : "Recorded"} data={item.after} />}
      {item.ip && <p className="text-ink-muted">From IP {item.ip}</p>}
    </div>
  );
}

function Block({ title, data }: { title: string; data: Record<string, unknown> }) {
  return (
    <div className="flex flex-col gap-1">
      <p className="font-medium text-ink-secondary">{title}</p>
      <pre className="overflow-x-auto font-mono whitespace-pre-wrap text-ink">
        {JSON.stringify(data, null, 2)}
      </pre>
    </div>
  );
}
