"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/choice";
import { Field, Input, Textarea } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { useTests } from "@/features/catalogue/queries";
import type { TestSummary } from "@/features/catalogue/schemas";
import { usePatient } from "@/features/patients/queries";
import { toApiError } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { formatTat } from "@/lib/format/catalogue";
import { sectionLabels } from "@/lib/format/labels";
import { formatKobo } from "@/lib/format/money";
import { formatAge, fullName, labToday, sexLabels } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import { newIdempotencyKey, useAddDoctor, useCreateRequest, useDoctorSearch } from "../queries";
import type { Doctor } from "../schemas";

/** New request (PAGES.md 15, FLOWS §3): doctor, tests, priority, clinical details. */
export function NewRequest({ patientId }: { patientId: string }) {
  const router = useRouter();
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const patient = usePatient(lab, patientId);
  const tests = useTests(lab);
  const create = useCreateRequest(lab);

  const [doctor, setDoctor] = useState<Doctor | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [priority, setPriority] = useState<"routine" | "stat">("routine");
  const [details, setDetails] = useState("");
  const [error, setError] = useState<string | null>(null);

  if (patient.isPending || tests.isPending) return <NewRequestSkeleton />;
  if (patient.isError || tests.isError) {
    return (
      <div className="flex flex-col items-start gap-3">
        <h1 className="text-display font-medium">We can&apos;t load this right now.</h1>
        <Button
          variant="link"
          onClick={() => {
            void patient.refetch();
            void tests.refetch();
          }}
        >
          Try again
        </Button>
      </div>
    );
  }

  const offered = tests.data.filter((t) => t.active);
  const chosen = offered.filter((t) => selected.has(t.id));
  const total = chosen.reduce((sum, t) => sum + (t.price_kobo ?? 0), 0);
  const sections = [...new Set(offered.map((t) => t.section))];

  function toggle(test: TestSummary) {
    setSelected((current) => {
      const next = new Set(current);
      if (next.has(test.id)) next.delete(test.id);
      else next.add(test.id);
      return next;
    });
  }

  async function submit() {
    setError(null);
    if (chosen.length === 0) {
      setError("Choose at least one test.");
      return;
    }
    try {
      const request = await create.mutateAsync({
        body: {
          patient_id: patientId,
          doctor_id: doctor?.id ?? null,
          priority,
          clinical_details: details.trim() || null,
          test_ids: chosen.map((t) => t.id),
        },
        key: newIdempotencyKey(),
      });
      router.push(`/l/${lab}/requests/${request.id}`);
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  const p = patient.data;
  return (
    <div className="flex max-w-5xl flex-col gap-10">
      <div className="flex flex-col gap-2">
        <Link
          href={`/l/${lab}/patients/${p.id}`}
          className="text-body text-ink-muted hover:text-ink"
        >
          ← {fullName(p)}
        </Link>
        <h1 className="text-display font-medium">New request</h1>
        <p className="text-body-lg text-ink-secondary">
          {fullName(p)} · {sexLabels[p.sex]}, {formatAge(p.date_of_birth, labToday(timezone))}
        </p>
      </div>

      <section className="flex flex-col gap-3">
        <h2 className="text-title font-medium">Requesting doctor</h2>
        <DoctorPicker lab={lab} value={doctor} onChange={setDoctor} />
      </section>

      <section className="flex flex-col gap-4">
        <h2 className="text-title font-medium">Tests</h2>
        {offered.length === 0 && (
          <p className="text-body-lg text-ink-secondary">
            No tests are offered yet. Your lab manager sets up the catalogue.
          </p>
        )}
        {sections.map((section) => (
          <fieldset key={section} className="flex flex-col">
            <legend className="mb-2 text-caption text-ink-muted">{sectionLabels[section]}</legend>
            {offered
              .filter((t) => t.section === section)
              .map((test) => {
                const unpriced = test.price_kobo === null;
                return (
                  <div
                    key={test.id}
                    className={cn(
                      "flex items-center justify-between gap-6 border-b border-hairline py-2",
                      unpriced && "text-ink-muted",
                    )}
                  >
                    <Checkbox
                      label={test.name}
                      hint={`${test.specimen} · ${formatTat(test.tat_minutes)}${unpriced ? " · No price yet: ask your lab manager" : ""}`}
                      checked={selected.has(test.id)}
                      disabled={unpriced}
                      onChange={() => toggle(test)}
                    />
                    <span className="font-mono">
                      {unpriced ? "–" : formatKobo(test.price_kobo ?? 0)}
                    </span>
                  </div>
                );
              })}
          </fieldset>
        ))}
      </section>

      <section className="grid gap-6 sm:grid-cols-[auto_1fr]">
        <fieldset className="flex flex-col gap-1">
          <legend className="mb-2 text-body font-medium">Priority</legend>
          {(["routine", "stat"] as const).map((value) => (
            <label key={value} className="flex cursor-pointer items-center gap-3 py-1">
              <input
                type="radio"
                name="priority"
                value={value}
                checked={priority === value}
                onChange={() => setPriority(value)}
                className="size-4 accent-primary"
              />
              <span className="text-body">
                {value === "routine" ? "Routine" : "STAT (urgent: first on the bench)"}
              </span>
            </label>
          ))}
        </fieldset>
        <Field
          label="Clinical details"
          optional
          hint="What the bench should know: diagnosis, drugs, fasting."
        >
          <Textarea rows={3} value={details} onChange={(event) => setDetails(event.target.value)} />
        </Field>
      </section>

      <div className="flex flex-wrap items-center gap-6 border-t border-hairline pt-6">
        <p className="text-body-lg">
          {chosen.length} {chosen.length === 1 ? "test" : "tests"} ·{" "}
          <span className="font-mono font-medium">{formatKobo(total)}</span>
        </p>
        <FormError message={error} />
        <div className="ml-auto flex items-center gap-6">
          <Button variant="link" asChild>
            <Link href={`/l/${lab}/patients/${p.id}`}>Cancel</Link>
          </Button>
          <Button
            size="lg"
            pending={create.isPending}
            pendingLabel="Creating request…"
            onClick={() => void submit()}
          >
            Create request
          </Button>
        </div>
      </div>
    </div>
  );
}

/** Pick the requesting doctor, add one, or leave it self-referred (decision 031). */
function DoctorPicker({
  lab,
  value,
  onChange,
}: {
  lab: string;
  value: Doctor | null;
  onChange: (doctor: Doctor | null) => void;
}) {
  const [text, setText] = useState("");
  const [query, setQuery] = useState("");
  useEffect(() => {
    const timer = setTimeout(() => setQuery(text), 300);
    return () => clearTimeout(timer);
  }, [text]);
  const doctors = useDoctorSearch(lab, query);
  const [adding, setAdding] = useState(false);

  if (value) {
    return (
      <div className="flex flex-wrap items-center gap-6">
        <p className="text-body-lg">
          {value.name}
          {value.facility && <span className="text-ink-secondary"> · {value.facility}</span>}
        </p>
        <Button variant="link" onClick={() => onChange(null)}>
          Change
        </Button>
      </div>
    );
  }

  return (
    <div className="flex max-w-2xl flex-col gap-3">
      <p className="text-body text-ink-secondary">
        Self-referred unless you choose a doctor. Critical results reach the doctor first.
      </p>
      <Field label="Find a doctor" hint="Name or hospital.">
        <Input
          type="search"
          autoComplete="off"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
      </Field>
      {doctors.isSuccess && doctors.data.length > 0 && (
        <ul className="flex flex-col">
          {doctors.data.map((doctor) => (
            <li key={doctor.id} className="border-b border-hairline">
              <button
                type="button"
                onClick={() => onChange(doctor)}
                className="w-full py-2 text-left transition-colors hover:bg-hover"
              >
                <span className="font-medium">{doctor.name}</span>
                {doctor.facility && (
                  <span className="text-ink-secondary"> · {doctor.facility}</span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
      {doctors.isSuccess && doctors.data.length === 0 && query.trim() && (
        <p className="text-body text-ink-secondary">No doctor matches.</p>
      )}
      <Button variant="link" className="self-start" onClick={() => setAdding(true)}>
        Add a doctor
      </Button>
      <AddDoctor
        lab={lab}
        open={adding}
        onOpenChange={setAdding}
        onAdded={onChange}
        startName={text}
      />
    </div>
  );
}

function AddDoctor({
  lab,
  open,
  onOpenChange,
  onAdded,
  startName,
}: {
  lab: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
  onAdded: (doctor: Doctor) => void;
  startName: string;
}) {
  const add = useAddDoctor(lab);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [facility, setFacility] = useState("");
  const [error, setError] = useState<string | null>(null);

  function close(next: boolean) {
    onOpenChange(next);
    if (next) setName(startName);
    else setError(null);
  }

  async function save() {
    setError(null);
    if (!name.trim()) {
      setError("Enter the doctor's name.");
      return;
    }
    try {
      const doctor = await add.mutateAsync({
        doctor: {
          name: name.trim(),
          ...(phone.trim() && { phone: phone.trim() }),
          ...(facility.trim() && { facility: facility.trim() }),
        },
        key: newIdempotencyKey(),
      });
      onAdded(doctor);
      close(false);
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <Modal
      open={open}
      onOpenChange={close}
      title="Add a doctor"
      description="Their phone is how critical results reach them. The same phone always means the same doctor."
    >
      <div className="flex flex-col gap-5">
        <FormError message={error} />
        <Field label="Name">
          <Input
            autoComplete="off"
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        </Field>
        <Field label="Phone" optional>
          <Input
            type="tel"
            autoComplete="off"
            value={phone}
            onChange={(event) => setPhone(event.target.value)}
          />
        </Field>
        <Field label="Hospital or clinic" optional>
          <Input
            autoComplete="off"
            value={facility}
            onChange={(event) => setFacility(event.target.value)}
          />
        </Field>
        <div className="flex items-center gap-6">
          <Button
            size="lg"
            pending={add.isPending}
            pendingLabel="Adding…"
            onClick={() => void save()}
          >
            Add doctor
          </Button>
          <Button variant="link" onClick={() => close(false)}>
            Cancel
          </Button>
        </div>
      </div>
    </Modal>
  );
}

function NewRequestSkeleton() {
  return (
    <SkeletonGroup label="Loading">
      <div className="flex max-w-5xl flex-col gap-8">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-5 w-64" />
        {Array.from({ length: 5 }, (_, i) => (
          <Skeleton key={i} className="h-10 w-full" />
        ))}
      </div>
    </SkeletonGroup>
  );
}
