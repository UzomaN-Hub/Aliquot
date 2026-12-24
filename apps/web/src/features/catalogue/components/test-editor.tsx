"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useFieldArray, useForm, useWatch, type UseFormRegister } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Checkbox, Select } from "@/components/ui/choice";
import { Field, FieldRow, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatAgeBand, formatTat, sexLabels, splitAge, toDays } from "@/lib/format/catalogue";
import { sectionLabels } from "@/lib/format/labels";
import { formatKobo, koboToNairaInput, nairaToKobo } from "@/lib/format/money";
import { useSessionStore } from "@/stores/session";

import type { TestChanges } from "../api";
import { ParameterFields } from "./parameter-fields";
import {
  newIdempotencyKey,
  useAddParameter,
  useReplaceRanges,
  useTest,
  useUpdateParameter,
  useUpdateTest,
} from "../queries";
import {
  emptyParameterRow,
  formulaLabels,
  parameterRowSchema,
  toParameterBody,
  type ParameterRow,
  parameterFormSchema,
  rangesFormSchema,
  testFormSchema,
  type Parameter,
  type ParameterForm,
  type Range,
  type RangeRow,
  type RangesForm,
  type TestDetail,
  type TestForm,
} from "../schemas";

/** Test editor (PAGES.md 30): price, turnaround, on/off; each result field's unit and ranges. */
export function TestEditor({ id }: { id: string }) {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const canEdit = session?.user.roles.includes("manager") ?? false;
  const test = useTest(lab, id);

  if (test.isPending) return <EditorSkeleton />;
  if (test.isError) {
    const missing = toApiError(test.error).status === 404;
    return (
      <div className="flex flex-col items-start gap-3">
        <h1 className="text-display font-medium">
          {missing ? "This test doesn't exist." : "We can't load this test right now."}
        </h1>
        {missing ? (
          <Button variant="link" asChild>
            <Link href={`/l/${lab}/catalogue`}>Back to the catalogue</Link>
          </Button>
        ) : (
          <Button variant="link" onClick={() => void test.refetch()}>
            Try again
          </Button>
        )}
      </div>
    );
  }

  const data = test.data;
  return (
    <div className="flex max-w-5xl flex-col gap-12">
      <div className="flex flex-col gap-2">
        <Link href={`/l/${lab}/catalogue`} className="text-body text-ink-muted hover:text-ink">
          ← Catalogue
        </Link>
        <h1 className="text-display font-medium">{data.name}</h1>
        <p className="text-body text-ink-secondary">
          <span className="font-mono">{data.code}</span> · {sectionLabels[data.section]} ·{" "}
          {data.specimen} ({data.container})
        </p>
      </div>

      {canEdit ? (
        <TestSettings lab={lab} test={data} />
      ) : (
        <dl className="grid gap-x-10 gap-y-4 sm:grid-cols-3">
          <Fact
            label="Price"
            value={data.price_kobo === null ? "Not set" : formatKobo(data.price_kobo)}
          />
          <Fact label="Turnaround" value={formatTat(data.tat_minutes)} />
          <Fact label="Status" value={data.active ? "Offered" : "Switched off"} />
        </dl>
      )}

      <section className="flex flex-col gap-6">
        <div className="flex flex-col gap-1">
          <h2 className="text-title font-medium">Result fields and reference ranges</h2>
          <p className="text-body text-ink-secondary">
            Results copy the unit and ranges in force when they&apos;re entered, so changes here
            never alter a reported result.
          </p>
        </div>
        {canEdit && <AddResultField lab={lab} testId={data.id} />}
        <div className="stagger flex flex-col">
          {data.parameters.map((parameter) => (
            <ParameterBlock
              key={parameter.id}
              lab={lab}
              testId={data.id}
              parameter={parameter}
              canEdit={canEdit}
            />
          ))}
        </div>
      </section>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1 border-b border-hairline pb-3">
      <dt className="text-caption text-ink-muted">{label}</dt>
      <dd className="text-body-lg">{value}</dd>
    </div>
  );
}

// ── Price, turnaround, on/off ────────────────────────────────────────────
function TestSettings({ lab, test }: { lab: string; test: TestDetail }) {
  const update = useUpdateTest(lab, test.id);
  const [formError, setFormError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const {
    register,
    handleSubmit,
    formState: { errors, isSubmitting, isDirty },
  } = useForm<TestForm>({
    resolver: zodResolver(testFormSchema),
    mode: "onSubmit",
    values: {
      name: test.name,
      price: test.price_kobo === null ? "" : koboToNairaInput(test.price_kobo),
      tat_minutes: String(test.tat_minutes),
      active: test.active,
    },
  });

  async function onSubmit(values: TestForm) {
    setFormError(null);
    setSaved(false);
    const changes: TestChanges = {
      name: values.name,
      price_kobo: values.price === "" ? null : nairaToKobo(values.price),
      tat_minutes: Number(values.tat_minutes),
      active: values.active,
    };
    try {
      await update.mutateAsync({ values: changes, key: newIdempotencyKey() });
      setSaved(true);
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  }

  return (
    <form
      noValidate
      onSubmit={handleSubmit(onSubmit)}
      className="flex flex-col gap-6 border-y border-hairline py-8"
    >
      <FormError message={formError} />
      <Field label="Name" error={errors.name?.message}>
        <Input autoComplete="off" {...register("name")} />
      </Field>
      <FieldRow columns={3}>
        <Field
          label="Price (₦)"
          hint={test.price_kobo === null ? "Not set yet: front desk can't request it." : undefined}
          error={errors.price?.message}
        >
          <Input inputMode="decimal" mono placeholder="e.g. 2500" {...register("price")} />
        </Field>
        <Field label="Turnaround (minutes)" error={errors.tat_minutes?.message}>
          <Input inputMode="numeric" mono {...register("tat_minutes")} />
        </Field>
        <Field label="Status">
          <Checkbox label="Offered: front desk can request it" {...register("active")} />
        </Field>
      </FieldRow>
      <div className="flex items-center gap-6">
        <Button type="submit" size="lg" pending={isSubmitting} pendingLabel="Saving…">
          Save changes
        </Button>
        <span role="status" className="text-body text-ink-secondary">
          {saved && !isDirty ? "Saved." : ""}
        </span>
      </div>
    </form>
  );
}

// ── One result field ─────────────────────────────────────────────────────
function ParameterBlock({
  lab,
  testId,
  parameter,
  canEdit,
}: {
  lab: string;
  testId: string;
  parameter: Parameter;
  canEdit: boolean;
}) {
  const numeric = parameter.value_type === "numeric";
  return (
    <article className="flex flex-col gap-4 border-b border-hairline py-6">
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <div>
          <h3 className="text-body-lg font-medium">
            {parameter.name}{" "}
            <span className="font-mono text-caption text-ink-muted">{parameter.code}</span>
          </h3>
          <p className="text-body text-ink-secondary">
            {numeric
              ? `${parameter.unit ?? "No unit"} · ${parameter.decimals} ${parameter.decimals === 1 ? "decimal place" : "decimal places"}`
              : parameter.value_type === "choice"
                ? "One of a list"
                : "Free text"}
            {parameter.formula && ` · ${formulaLabels[parameter.formula] ?? "Calculated"}`}
          </p>
        </div>
        {canEdit && (
          <div className="flex items-center gap-6">
            <EditParameter lab={lab} testId={testId} parameter={parameter} />
            {numeric && <EditRanges lab={lab} testId={testId} parameter={parameter} />}
          </div>
        )}
      </div>
      {numeric && <RangesTable ranges={parameter.ranges} decimals={parameter.decimals} />}
      {parameter.value_type === "choice" && (
        <p className="text-body">
          <span className="text-ink-muted">Answers: </span>
          {(parameter.choices ?? []).join(" · ")}
        </p>
      )}
      {parameter.value_type === "text" && (
        <p className="text-body text-ink-muted">Free text: no range or flag.</p>
      )}
    </article>
  );
}

function limit(value: number | null, decimals: number): string {
  return value === null ? "–" : value.toFixed(decimals);
}

function RangesTable({ ranges, decimals }: { ranges: Range[]; decimals: number }) {
  if (ranges.length === 0) {
    return (
      <p className="font-semibold text-eosin-text">
        No reference range: results won&apos;t be flagged.
      </p>
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] border-collapse text-left text-body">
        <thead>
          <tr className="border-b border-hairline text-caption text-ink-muted">
            <th scope="col" className="py-2 pr-6 font-normal">
              Who
            </th>
            <th scope="col" className="py-2 pr-6 text-right font-normal">
              Normal
            </th>
            <th scope="col" className="py-2 pr-6 text-right font-normal">
              Critical low <span className="font-mono">CL</span>
            </th>
            <th scope="col" className="py-2 text-right font-normal">
              Critical high <span className="font-mono">CH</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {ranges.map((range, i) => (
            <tr key={i} className="border-b border-hairline last:border-b-0">
              <td className="py-2 pr-6">
                {sexLabels[range.sex]},{" "}
                {formatAgeBand(range.age_min_days, range.age_max_days).toLowerCase()}
              </td>
              <td className="pr-6 text-right font-mono">
                {range.low === null && range.high !== null
                  ? `≤ ${limit(range.high, decimals)}`
                  : range.high === null && range.low !== null
                    ? `≥ ${limit(range.low, decimals)}`
                    : `${limit(range.low, decimals)} – ${limit(range.high, decimals)}`}
              </td>
              <td className="pr-6 text-right font-mono">
                {range.critical_low === null ? "–" : `< ${limit(range.critical_low, decimals)}`}
              </td>
              <td className="text-right font-mono">
                {range.critical_high === null ? "–" : `> ${limit(range.critical_high, decimals)}`}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

// ── Editing a field's name, unit, decimals ───────────────────────────────
function EditParameter({
  lab,
  testId,
  parameter,
}: {
  lab: string;
  testId: string;
  parameter: Parameter;
}) {
  const [open, setOpen] = useState(false);
  const update = useUpdateParameter(lab, testId, parameter.id);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ParameterForm>({
    resolver: zodResolver(parameterFormSchema),
    mode: "onSubmit",
    values: {
      name: parameter.name,
      unit: parameter.unit ?? "",
      decimals: String(parameter.decimals),
    },
  });

  function close(next: boolean) {
    setOpen(next);
    if (!next) {
      reset();
      setFormError(null);
    }
  }

  async function onSubmit(values: ParameterForm) {
    setFormError(null);
    try {
      await update.mutateAsync({
        values: {
          name: values.name,
          ...(values.unit !== "" && { unit: values.unit }),
          decimals: Number(values.decimals),
        },
        key: newIdempotencyKey(),
      });
      close(false);
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  }

  return (
    <>
      <Button variant="link" onClick={() => setOpen(true)}>
        Edit field
      </Button>
      <Modal
        open={open}
        onOpenChange={close}
        title={`${parameter.name}: name and unit`}
        description="Results already entered keep the unit they were entered with."
      >
        <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6">
          <FormError message={formError} />
          <Field label="Name" error={errors.name?.message}>
            <Input autoComplete="off" {...register("name")} />
          </Field>
          <Field label="Unit" error={errors.unit?.message}>
            <Input autoComplete="off" spellCheck={false} {...register("unit")} />
          </Field>
          <Field label="Decimal places" error={errors.decimals?.message}>
            <Input inputMode="numeric" mono {...register("decimals")} />
          </Field>
          <div className="flex items-center gap-6">
            <Button type="submit" size="lg" pending={isSubmitting} pendingLabel="Saving…">
              Save field
            </Button>
            <Button variant="link" onClick={() => close(false)}>
              Keep as is
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}

// ── Editing ranges ───────────────────────────────────────────────────────
const emptyRow: RangeRow = {
  sex: "any",
  from: "18",
  fromUnit: "years",
  to: "",
  toUnit: "years",
  low: "",
  high: "",
  critical_low: "",
  critical_high: "",
};

function toRow(range: Range): RangeRow {
  const from = splitAge(range.age_min_days);
  const to = range.age_max_days === null ? null : splitAge(range.age_max_days);
  const text = (value: number | null) => (value === null ? "" : String(value));
  return {
    sex: range.sex,
    from: String(from.value),
    fromUnit: from.unit,
    to: to ? String(to.value) : "",
    toUnit: to ? to.unit : "years",
    low: text(range.low),
    high: text(range.high),
    critical_low: text(range.critical_low),
    critical_high: text(range.critical_high),
  };
}

function toRange(row: RangeRow): Range {
  const num = (value: string) => (value === "" ? null : Number(value));
  return {
    sex: row.sex,
    age_min_days: toDays(Number(row.from), row.fromUnit),
    age_max_days: row.to === "" ? null : toDays(Number(row.to), row.toUnit),
    low: num(row.low),
    high: num(row.high),
    critical_low: num(row.critical_low),
    critical_high: num(row.critical_high),
  };
}

function EditRanges({
  lab,
  testId,
  parameter,
}: {
  lab: string;
  testId: string;
  parameter: Parameter;
}) {
  const [open, setOpen] = useState(false);
  const replace = useReplaceRanges(lab, testId, parameter.id);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<RangesForm>({
    resolver: zodResolver(rangesFormSchema),
    mode: "onSubmit",
    values: { rows: parameter.ranges.map(toRow) },
  });
  const rows = useFieldArray({ control, name: "rows" });

  function close(next: boolean) {
    setOpen(next);
    if (!next) {
      reset();
      setFormError(null);
    }
  }

  async function onSubmit(values: RangesForm) {
    setFormError(null);
    try {
      await replace.mutateAsync({ values: values.rows.map(toRange), key: newIdempotencyKey() });
      close(false);
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  }

  const unit = parameter.unit ? ` (${parameter.unit})` : "";
  return (
    <>
      <Button variant="link" onClick={() => setOpen(true)}>
        Edit ranges
      </Button>
      <Modal
        open={open}
        onOpenChange={close}
        size="wide"
        title={`${parameter.name}: reference ranges`}
        description="One row per sex and age band. Saving retires the current ranges (kept in the record) and uses these from now on. Leave a limit empty if it doesn't apply."
      >
        <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6">
          <FormError message={formError} />
          <div className="overflow-x-auto">
            <table className="w-full min-w-[900px] border-collapse text-left text-body">
              <thead>
                <tr className="border-b border-hairline text-caption text-ink-muted">
                  <th className="py-2 pr-3 font-normal">Sex</th>
                  <th className="py-2 pr-3 font-normal">From age</th>
                  <th className="py-2 pr-3 font-normal">To under (empty: no limit)</th>
                  <th className="py-2 pr-3 font-normal">Low{unit}</th>
                  <th className="py-2 pr-3 font-normal">High{unit}</th>
                  <th className="py-2 pr-3 font-normal">Critical low</th>
                  <th className="py-2 pr-3 font-normal">Critical high</th>
                  <th className="py-2 font-normal">
                    <span className="sr-only">Remove</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.fields.map((field, i) => {
                  const rowErrors = errors.rows?.[i];
                  const label = (what: string) => `Row ${i + 1}: ${what}`;
                  return (
                    <tr key={field.id} className="border-b border-hairline align-top">
                      <td className="py-2 pr-3">
                        <Field label={label("sex")} hideLabel>
                          <Select {...register(`rows.${i}.sex`)}>
                            <option value="any">Any</option>
                            <option value="M">Male</option>
                            <option value="F">Female</option>
                          </Select>
                        </Field>
                      </td>
                      <td className="py-2 pr-3">
                        <div className="flex gap-2">
                          <Field
                            label={label("from age")}
                            hideLabel
                            error={rowErrors?.from?.message}
                          >
                            <Input
                              inputMode="numeric"
                              mono
                              className="w-16"
                              {...register(`rows.${i}.from`)}
                            />
                          </Field>
                          <Field label={label("from age unit")} hideLabel>
                            <Select {...register(`rows.${i}.fromUnit`)}>
                              <option value="days">days</option>
                              <option value="months">months</option>
                              <option value="years">years</option>
                            </Select>
                          </Field>
                        </div>
                      </td>
                      <td className="py-2 pr-3">
                        <div className="flex gap-2">
                          <Field label={label("to age")} hideLabel error={rowErrors?.to?.message}>
                            <Input
                              inputMode="numeric"
                              mono
                              className="w-16"
                              {...register(`rows.${i}.to`)}
                            />
                          </Field>
                          <Field label={label("to age unit")} hideLabel>
                            <Select {...register(`rows.${i}.toUnit`)}>
                              <option value="days">days</option>
                              <option value="months">months</option>
                              <option value="years">years</option>
                            </Select>
                          </Field>
                        </div>
                      </td>
                      {(["low", "high", "critical_low", "critical_high"] as const).map((name) => (
                        <td key={name} className="py-2 pr-3">
                          <Field
                            label={label(name.replace("_", " "))}
                            hideLabel
                            error={rowErrors?.[name]?.message}
                          >
                            <Input
                              inputMode="decimal"
                              mono
                              className="w-24"
                              {...register(`rows.${i}.${name}`)}
                            />
                          </Field>
                        </td>
                      ))}
                      <td className="py-2">
                        <Button variant="link" onClick={() => rows.remove(i)}>
                          Remove
                        </Button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <Button variant="link" className="self-start" onClick={() => rows.append(emptyRow)}>
            Add a row
          </Button>
          <div className="flex items-center gap-6">
            <Button type="submit" size="lg" pending={isSubmitting} pendingLabel="Saving…">
              Save ranges
            </Button>
            <Button variant="link" onClick={() => close(false)}>
              Keep as is
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}

function EditorSkeleton() {
  return (
    <SkeletonGroup label="Loading the test">
      <div className="flex max-w-5xl flex-col gap-8">
        <Skeleton className="h-10 w-96" />
        <Skeleton className="h-5 w-72" />
        <Skeleton className="h-32 w-full" />
        {Array.from({ length: 3 }, (_, i) => (
          <Skeleton key={i} className="h-20 w-full" />
        ))}
      </div>
    </SkeletonGroup>
  );
}

/** Another result field on this test (decision 032). */
function AddResultField({ lab, testId }: { lab: string; testId: string }) {
  const [open, setOpen] = useState(false);
  const add = useAddParameter(lab, testId);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<ParameterRow>({
    resolver: zodResolver(parameterRowSchema),
    mode: "onSubmit",
    defaultValues: emptyParameterRow,
  });
  const valueType = useWatch({ control, name: "value_type" });

  function close(next: boolean) {
    setOpen(next);
    if (!next) {
      reset(emptyParameterRow);
      setFormError(null);
    }
  }

  async function onSubmit(values: ParameterRow) {
    setFormError(null);
    try {
      await add.mutateAsync({ values: toParameterBody(values), key: newIdempotencyKey() });
      close(false);
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.field === "code") setError("code", { message: apiError.message });
      else setFormError(apiError.message);
    }
  }

  return (
    <>
      <Button variant="link" className="self-start" onClick={() => setOpen(true)}>
        Add a result field
      </Button>
      <Modal
        open={open}
        onOpenChange={close}
        size="wide"
        title="Add a result field"
        description="What the bench will enter for this test. Set its ranges after adding it."
      >
        <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6">
          <FormError message={formError} />
          <ParameterFields
            register={register as unknown as UseFormRegister<Record<string, unknown>>}
            prefix=""
            valueType={valueType}
            errors={errors}
          />
          <div className="flex items-center gap-6">
            <Button type="submit" size="lg" pending={isSubmitting} pendingLabel="Adding…">
              Add field
            </Button>
            <Button variant="link" onClick={() => close(false)}>
              Cancel
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}
