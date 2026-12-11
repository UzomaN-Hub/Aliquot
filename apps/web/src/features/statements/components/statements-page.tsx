"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox, Select } from "@/components/ui/choice";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatDate, formatDateTime } from "@/lib/format/dates";
import { sectionLabels } from "@/lib/format/labels";
import { labToday } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import { askForStatement } from "../api";
import { statementKeys, useStatements } from "../queries";
import { codeField } from "../schemas";

const SECTIONS = ["chem_path", "haematology", "microbiology"] as const;

/**
 * Lab statements (PAGES 33, decision 060): the Manager's record of what the lab did in
 * a period, for audits. Making one asks for the authenticator code; it is read on
 * screen here; a download asks for the code again and a reason. Never emailed.
 */
export function StatementsPage() {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const statements = useStatements(lab);

  return (
    <div className="flex max-w-4xl flex-col gap-12">
      <header className="flex flex-col gap-2">
        <h1 className="text-title font-medium">Lab statements</h1>
        <p className="text-body text-ink-secondary">
          What the lab did in a period: samples received, rejected and released, tests, turnaround
          and critical results, per section. A detailed statement adds every sample with its
          patient. Statements are read here; a download needs your code again and a reason, and
          every opening is recorded.
        </p>
      </header>

      <Ask lab={lab} timezone={timezone} />

      <section aria-labelledby="made-heading" className="flex flex-col gap-3">
        <h2 id="made-heading" className="text-body-lg font-semibold">
          Made so far
        </h2>
        {statements.isPending ? (
          <SkeletonGroup label="Loading statements">
            <Skeleton className="h-24 w-full" />
          </SkeletonGroup>
        ) : statements.isError ? (
          <FormError message={statements.error.message} />
        ) : statements.data.length === 0 ? (
          <EmptyState message="No statements yet. Make the first one above." />
        ) : (
          <ul className="flex flex-col divide-y divide-hairline border-y border-hairline">
            {statements.data.map((s) => (
              <li
                key={s.id}
                aria-label={`Statement ${s.period_from} to ${s.period_to}`}
                className="flex flex-wrap items-baseline justify-between gap-4 py-3"
              >
                <div className="flex flex-col">
                  <span className="font-medium">
                    {formatDate(s.period_from, timezone)} to {formatDate(s.period_to, timezone)}
                  </span>
                  <span className="text-caption text-ink-secondary">
                    {s.sections.map((x) => sectionLabels[x]).join(", ")} ·{" "}
                    {s.kind === "detailed" ? "Detailed (with patients)" : "Summary"} · asked by{" "}
                    {s.requested_by}, {formatDateTime(s.requested_at, timezone)}
                  </span>
                </div>
                {s.status === "ready" ? (
                  <Link
                    href={`/l/${lab}/statements/${s.id}`}
                    className="text-body font-medium text-ink underline underline-offset-4"
                  >
                    Read it
                  </Link>
                ) : (
                  <span role="status" className="text-body text-ink-muted">
                    {s.status === "failed" ? "Couldn't be made" : "Being made…"}
                  </span>
                )}
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

function Ask({ lab, timezone }: { lab: string; timezone: string }) {
  const queryClient = useQueryClient();
  const today = labToday(timezone);
  const monthStart = `${today.slice(0, 8)}01`;
  const [from, setFrom] = useState(monthStart);
  const [to, setTo] = useState(today);
  const [sections, setSections] = useState<string[]>([...SECTIONS]);
  const [kind, setKind] = useState<"summary" | "detailed">("summary");
  const [code, setCode] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setDone(false);
    if (!from || !to || from > to) return setError("Choose a period that ends after it starts.");
    if (sections.length === 0) return setError("Choose at least one section.");
    const checked = codeField.safeParse(code);
    if (!checked.success) return setError(checked.error.issues[0]?.message ?? "Check the code.");
    setPending(true);
    try {
      await askForStatement(lab, {
        period_from: from,
        period_to: to,
        sections,
        kind,
        code: checked.data,
      });
      setCode("");
      setDone(true);
      await queryClient.invalidateQueries({ queryKey: statementKeys.list(lab) });
    } catch (failure) {
      setError(toApiError(failure).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <form
      noValidate
      onSubmit={(e) => void submit(e)}
      aria-label="Make a statement"
      className="flex flex-col gap-5 rounded-panel border border-hairline p-5"
    >
      <h2 className="text-body-lg font-semibold">Make a statement</h2>
      <FormError message={error} />
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="From">
          <Input type="date" value={from} max={today} onChange={(e) => setFrom(e.target.value)} />
        </Field>
        <Field label="To">
          <Input type="date" value={to} max={today} onChange={(e) => setTo(e.target.value)} />
        </Field>
        <Field label="Version">
          <Select value={kind} onChange={(e) => setKind(e.target.value as "summary" | "detailed")}>
            <option value="summary">Summary (counts only)</option>
            <option value="detailed">Detailed (every sample, with patients)</option>
          </Select>
        </Field>
      </div>
      <fieldset className="flex flex-col gap-1">
        <legend className="mb-1 text-body font-medium">Sections</legend>
        <div className="flex flex-wrap gap-x-8">
          {SECTIONS.map((s) => (
            <Checkbox
              key={s}
              label={sectionLabels[s]}
              checked={sections.includes(s)}
              onChange={(e) =>
                setSections(e.target.checked ? [...sections, s] : sections.filter((x) => x !== s))
              }
            />
          ))}
        </div>
      </fieldset>
      <Field
        label="Authenticator code"
        hint="The 6-digit code from your authenticator app, now."
        className="max-w-xs"
      >
        <Input
          mono
          inputMode="numeric"
          autoComplete="one-time-code"
          maxLength={6}
          value={code}
          onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
        />
      </Field>
      <div className="flex items-center gap-6">
        <Button type="submit" size="lg" pending={pending} pendingLabel="Asking…">
          Make the statement
        </Button>
        <span role="status" className="text-body text-ink-secondary">
          {done ? "Asked. It appears below when it's ready." : ""}
        </span>
      </div>
    </form>
  );
}
