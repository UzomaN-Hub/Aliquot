"use client";

import Link from "next/link";
import { useRef, useState } from "react";

import { Banner } from "@/components/ui/banner";
import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/choice";
import { Field, Input, Textarea } from "@/components/ui/field";
import { Flag, FlagKey, type ResultFlag } from "@/components/ui/flag";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format/dates";
import { sectionLabels } from "@/lib/format/labels";
import { formatAge, labToday } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import {
  calculate,
  differentialTotal,
  flagFor,
  parseNumber,
  rangeText,
  roundHalfUp,
} from "../clinical";
import { useAmend, useSaveResults, useSheet } from "../queries";
import type { Sheet, SheetParameter } from "../schemas";

/**
 * Result entry, Chemical Pathology (PAGES.md 21, FLOWS §4.3, decision 037).
 *
 * A grid: type a value, see its flag at once, press Enter for the next field.
 * Calculated rows fill themselves. On save the server rounds, flags and calculates
 * again; what it returns is what's stored, and the page shows exactly that.
 */
export type EntryMode = "enter" | "amend";

export function ResultEntry({ sampleId, mode = "enter" }: { sampleId: string; mode?: EntryMode }) {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const sheet = useSheet(lab, sampleId);
  // Kept here: the form below starts afresh from the stored values after each save.
  const [saved, setSaved] = useState<string | null>(null);

  const back =
    mode === "amend" ? (
      <Link
        href={`/l/${lab}/samples/${sampleId}/review`}
        className="text-body text-ink-muted hover:text-ink"
      >
        ← Review
      </Link>
    ) : (
      <Link href={`/l/${lab}/worklist`} className="text-body text-ink-muted hover:text-ink">
        ← Worklist
      </Link>
    );

  if (sheet.isPending) {
    return (
      <SkeletonGroup label="Loading the sample">
        <div className="flex flex-col gap-6">
          <Skeleton className="h-10 w-72" />
          <Skeleton className="h-5 w-56" />
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-9 w-full max-w-3xl" />
          ))}
        </div>
      </SkeletonGroup>
    );
  }
  if (sheet.isError) {
    const error = toApiError(sheet.error);
    return (
      <div className="flex flex-col items-start gap-3">
        {back}
        <h1 className="text-title font-medium">
          {error.status === 404 ? "This sample doesn't exist." : "We can't open this sample."}
        </h1>
        <p className="text-body-lg text-ink-secondary">{error.message}</p>
        {error.status !== 403 && error.status !== 404 && (
          <Button variant="link" onClick={() => void sheet.refetch()}>
            Try again
          </Button>
        )}
      </div>
    );
  }
  // Keyed by the server's latest versions: after a save, the form starts from what's stored.
  const version = sheet.data.tests
    .flatMap((t) => t.parameters.map((p) => p.current?.version ?? 0))
    .join(".");
  return (
    <EntryForm
      key={version}
      lab={lab}
      mode={mode}
      sheet={sheet.data}
      timezone={timezone}
      back={back}
      saved={saved}
      setSaved={setSaved}
    />
  );
}

type Typed = Record<string, string>; // parameter id → text in the box

function EntryForm({
  lab,
  mode,
  sheet,
  timezone,
  back,
  saved,
  setSaved,
}: {
  lab: string;
  mode: EntryMode;
  sheet: Sheet;
  timezone: string;
  back: React.ReactNode;
  saved: string | null;
  setSaved: (message: string | null) => void;
}) {
  const enter = useSaveResults(lab, sheet.sample_id);
  const amend = useAmend(lab, sheet.sample_id);
  const save = mode === "amend" ? amend : enter;
  // Entry while on the bench; amendment only after release (decision 039).
  const editable = mode === "amend" ? sheet.can_amend : sheet.can_edit;
  const [reason, setReason] = useState("");
  const [typed, setTyped] = useState<Typed>(() =>
    Object.fromEntries(
      sheet.tests.flatMap((t) =>
        t.parameters.filter((p) => !p.formula).map((p) => [p.id, p.current?.value ?? ""]),
      ),
    ),
  );
  const [error, setError] = useState<{ field?: string; message: string } | null>(null);
  const inputs = useRef<(HTMLInputElement | HTMLSelectElement | null)[]>([]);
  let index = 0;

  const patient = sheet.patient;
  const age = formatAge(patient.date_of_birth, labToday(timezone));

  async function onSave(event: React.FormEvent) {
    event.preventDefault();
    setError(null);
    setSaved(null);
    const body = {
      tests: sheet.tests
        .map((test) => ({
          test_id: test.id,
          values: test.parameters
            .filter((p) => !p.formula && (typed[p.id] ?? "").trim() !== "")
            .map((p) => ({ parameter_id: p.id, value: (typed[p.id] ?? "").trim() })),
        }))
        .filter((test) => test.values.length > 0),
    };
    if (body.tests.length === 0) {
      setError({ message: "Type at least one result first." });
      return;
    }
    if (mode === "amend") {
      if (reason.trim().length < 3) {
        setError({ field: "reason", message: "Say why the result is amended." });
        return;
      }
      try {
        await amend.mutateAsync({ ...body, reason: reason.trim() });
        setSaved("Amended. The old values are kept, and the report will show it as amended.");
      } catch (failure) {
        const apiError = toApiError(failure);
        setError({ field: apiError.field ?? undefined, message: apiError.message });
      }
      return;
    }
    try {
      const after = await enter.mutateAsync(body);
      const missing = after.tests.reduce(
        (count, t) => count + t.parameters.filter((p) => !p.formula && !p.current).length,
        0,
      );
      setSaved(
        missing === 0
          ? "Saved. All results are in: the sample goes to verification."
          : `Saved. ${missing} ${missing === 1 ? "result" : "results"} still to enter.`,
      );
    } catch (failure) {
      const apiError = toApiError(failure);
      setError({ field: apiError.field ?? undefined, message: apiError.message });
    }
  }

  function next(from: number) {
    inputs.current[from + 1]?.focus();
  }

  return (
    <form
      noValidate
      onSubmit={(event) => void onSave(event)}
      className="flex max-w-5xl flex-col gap-8"
    >
      <div className="flex flex-col gap-2">
        {back}
        <p className="flex flex-wrap items-baseline gap-x-4 font-mono text-figure">
          {sheet.barcode}
          {sheet.is_stat && (
            <span className="font-sans text-body font-semibold text-eosin-text">STAT</span>
          )}
        </p>
        <h1 className="text-display font-medium">{patient.name}</h1>
        <p className="text-body text-ink-secondary">
          {patient.sex === "F" ? "Female" : "Male"}, {age}
          {patient.dob_estimated && " (estimated)"} · Lab no. {sheet.lab_no} ·{" "}
          {sectionLabels[sheet.section]}
          {sheet.due_at && ` · Due ${formatDateTime(sheet.due_at, timezone)}`}
        </p>
        {sheet.clinical_details && (
          <p className="text-body text-ink-secondary">Clinical details: {sheet.clinical_details}</p>
        )}
      </div>

      {mode === "amend" && editable && !saved && (
        <Banner severity="warning">
          Amending released results. Change only what was wrong; every change keeps the old value
          and your reason.
        </Banner>
      )}
      {mode === "amend" && !editable && (
        <Banner severity="info">
          Only released results can be amended, by the section&apos;s Chief Scientist.
        </Banner>
      )}
      {mode === "enter" && !sheet.can_edit && (
        <Banner severity="info">
          {sheet.status === "received" ||
          sheet.status === "in_progress" ||
          sheet.status === "resulted"
            ? "Results can't be changed here."
            : sheet.status === "released"
              ? "These results are released. Changes go through an amendment."
              : "Results can be entered once this sample is received at reception."}
        </Banner>
      )}
      {sheet.sent_back && !saved && (
        <Banner severity="warning">Sent back by verification: {sheet.sent_back}</Banner>
      )}
      {saved && <Banner severity="success">{saved}</Banner>}
      <FormError message={error && !error.field ? error.message : null} />

      {sheet.tests.map((test) => {
        const numbers: Record<string, number> = {};
        for (const p of test.parameters) {
          const text = p.formula ? null : parseNumber(typed[p.id] ?? "");
          if (text !== null) numbers[p.code] = Number(roundHalfUp(text, p.decimals));
        }
        return (
          <section
            key={test.id}
            aria-labelledby={`test-${test.id}`}
            className="flex flex-col gap-2"
          >
            <h2 id={`test-${test.id}`} className="text-title font-medium">
              {test.name}
            </h2>
            <table className="w-full table-fixed border-collapse text-left text-body">
              <colgroup>
                <col className="w-[30%]" />
                <col className="w-[22%]" />
                <col className="w-[14%]" />
                <col className="w-[10%]" />
                <col className="w-[24%]" />
              </colgroup>
              <thead>
                <tr className="border-b border-hairline text-caption text-ink-muted">
                  <th scope="col" className="py-2 pr-4 font-normal">
                    Parameter
                  </th>
                  <th scope="col" className="py-2 pr-4 font-normal">
                    Result
                  </th>
                  <th scope="col" className="py-2 pr-4 font-normal">
                    Unit
                  </th>
                  <th scope="col" className="py-2 pr-4 font-normal">
                    Flag
                  </th>
                  <th scope="col" className="py-2 font-normal">
                    Reference range
                  </th>
                </tr>
              </thead>
              <tbody>
                {test.parameters.map((p) => {
                  const position = p.formula ? -1 : index++;
                  return (
                    <Row
                      key={p.id}
                      param={p}
                      text={typed[p.id] ?? ""}
                      numbers={numbers}
                      sex={patient.sex}
                      ageYears={patient.age_years}
                      disabled={!editable || save.isPending}
                      fieldError={error?.field === `value:${p.id}` ? error.message : null}
                      register={(element) => {
                        if (position >= 0) inputs.current[position] = element;
                      }}
                      onChange={(value) => setTyped((all) => ({ ...all, [p.id]: value }))}
                      onEnter={() => next(position)}
                    />
                  );
                })}
              </tbody>
            </table>
            <DifferentialTotal numbers={numbers} />
          </section>
        );
      })}
      <FlagKey />

      {editable && mode === "amend" && (
        <Field
          label="Reason for the amendment"
          hint="Kept with each changed value and shown on the report."
          error={error?.field === "reason" ? error.message : undefined}
          className="max-w-2xl"
        >
          <Textarea rows={2} value={reason} onChange={(event) => setReason(event.target.value)} />
        </Field>
      )}
      {editable && (
        <div className="flex items-center gap-6 border-t border-hairline pt-6">
          <Button type="submit" size="lg" pending={save.isPending} pendingLabel="Saving…">
            {mode === "amend" ? "Save amendment" : "Save results"}
          </Button>
          <p className="text-caption text-ink-muted">
            Flags show as you type. The server checks every value again when you save.
          </p>
        </div>
      )}
    </form>
  );
}

function Row({
  param,
  text,
  numbers,
  sex,
  ageYears,
  disabled,
  fieldError,
  register,
  onChange,
  onEnter,
}: {
  param: SheetParameter;
  text: string;
  numbers: Record<string, number>;
  sex: string;
  ageYears: number;
  disabled: boolean;
  fieldError: string | null;
  register: (element: HTMLInputElement | HTMLSelectElement | null) => void;
  onChange: (value: string) => void;
  onEnter: () => void;
}) {
  let shownFlag: ResultFlag | null = null;
  let calcValue: string | null = null;
  let calcNote: string | null = null;
  let notANumber = false;

  if (param.formula) {
    const worked = calculate(param.formula, numbers, sex, ageYears);
    if (worked.value !== null) {
      calcValue = roundHalfUp(worked.value.toFixed(10), param.decimals);
      shownFlag = flagFor(Number(calcValue), param.range);
    } else {
      calcNote = worked.note;
    }
  } else if (param.value_type === "numeric" && text.trim() !== "") {
    const parsed = parseNumber(text);
    if (parsed === null) notANumber = true;
    else shownFlag = flagFor(Number(roundHalfUp(parsed, param.decimals)), param.range);
  }
  const critical = shownFlag === "CH" || shownFlag === "CL";
  const label = `${param.name} result`;

  return (
    <>
      <tr className="h-11 border-b border-hairline align-middle">
        <th scope="row" className="truncate pr-4 font-normal" title={param.name}>
          {param.name}
          {param.formula && <span className="ml-2 text-caption text-ink-muted">Calculated</span>}
        </th>
        <td className="pr-4">
          {param.formula ? (
            <span className="font-mono" aria-label={label}>
              {calcValue ?? "—"}
            </span>
          ) : (
            // The column header names the column; the hidden label names the row.
            <Field
              label={label}
              hideLabel
              error={fieldError ?? (notANumber ? "Enter a number." : undefined)}
            >
              {param.value_type === "choice" ? (
                <Select
                  ref={register}
                  value={text}
                  disabled={disabled}
                  onChange={(event) => onChange(event.target.value)}
                >
                  <option value="">Choose…</option>
                  {(param.choices ?? []).map((choice) => (
                    <option key={choice} value={choice}>
                      {choice}
                    </option>
                  ))}
                </Select>
              ) : (
                <Input
                  ref={register}
                  mono={param.value_type === "numeric"}
                  inputMode={param.value_type === "numeric" ? "decimal" : undefined}
                  autoComplete="off"
                  spellCheck={false}
                  disabled={disabled}
                  value={text}
                  className={critical ? "text-eosin-text" : undefined}
                  onChange={(event) => onChange(event.target.value)}
                  onKeyDown={(event) => {
                    if (event.key === "Enter") {
                      event.preventDefault();
                      onEnter();
                    }
                  }}
                />
              )}
            </Field>
          )}
        </td>
        <td className="truncate pr-4 text-ink-secondary">{param.unit ?? ""}</td>
        <td className="pr-4">{shownFlag && <Flag flag={shownFlag} />}</td>
        <td className="truncate font-mono text-ink-secondary">
          {param.range ? (
            rangeText(param.range)
          ) : param.range_note ? (
            <span className="font-sans text-caption">No range for this age</span>
          ) : (
            ""
          )}
        </td>
      </tr>
      {(critical || calcNote) && (
        <tr>
          <td colSpan={5} className="pb-2 text-caption">
            {critical && (
              <span className="font-semibold text-eosin-text">
                ! Critical. Phone the requesting doctor now, and note who you told.
              </span>
            )}
            {calcNote && <span className="text-ink-muted">{calcNote}</span>}
          </td>
        </tr>
      )}
    </>
  );
}

/** Under the FBC: the differential's total as you type, so a slip shows before saving. */
function DifferentialTotal({ numbers }: { numbers: Record<string, number> }) {
  const found = differentialTotal(numbers);
  if (!found) return null;
  return (
    <p
      role={found.off ? "alert" : "status"}
      className={found.off ? "text-body text-eosin-text" : "text-caption text-ink-muted"}
    >
      Differential total: <span className="font-mono">{found.total.toFixed(1)}%</span>
      {found.off && ". It must total 100%: check the counts before saving."}
    </p>
  );
}
