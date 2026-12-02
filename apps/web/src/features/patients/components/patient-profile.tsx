"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/choice";
import { Field, Input, Textarea } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatDate } from "@/lib/format/dates";
import { formatAge, formatPhone, fullName, labToday, sexLabels } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import type { PatientChanges } from "../api";
import { newIdempotencyKey, usePatient, useUpdatePatient } from "../queries";
import type { Patient } from "../schemas";

/** Patient profile (PAGES.md 14): details, corrections (Front Desk), request history. */
export function PatientProfile({ id }: { id: string }) {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const canEdit = session?.user.roles.includes("front_desk") ?? false;
  const patient = usePatient(lab, id);

  if (patient.isPending) return <ProfileSkeleton />;
  if (patient.isError) {
    const missing = toApiError(patient.error).status === 404;
    return (
      <div className="flex flex-col items-start gap-3">
        <h1 className="text-title font-medium">
          {missing ? "This patient doesn't exist." : "We can't load this patient right now."}
        </h1>
        {missing ? (
          <Button variant="link" asChild>
            <Link href={`/l/${lab}/patients`}>Back to patients</Link>
          </Button>
        ) : (
          <Button variant="link" onClick={() => void patient.refetch()}>
            Try again
          </Button>
        )}
      </div>
    );
  }

  const data = patient.data;
  const age = formatAge(data.date_of_birth, labToday(timezone));
  return (
    <div className="flex max-w-4xl flex-col gap-10">
      <div className="flex flex-col gap-2">
        <Link href={`/l/${lab}/patients`} className="text-body text-ink-muted hover:text-ink">
          ← Patients
        </Link>
        <h1 className="text-display font-medium">{fullName(data)}</h1>
        <p className="text-body-lg text-ink-secondary">
          {sexLabels[data.sex]}, {age}
          {data.dob_estimated && " (age estimated)"}
        </p>
      </div>

      <dl className="stagger grid gap-x-10 gap-y-6 [--stagger-start:120ms] sm:grid-cols-2">
        <Fact
          label="Date of birth"
          value={`${formatDate(`${data.date_of_birth}T12:00:00Z`)}${data.dob_estimated ? " (estimated from age)" : ""}`}
        />
        <Fact label="Phone" value={formatPhone(data.phone) || "Not given"} mono={!!data.phone} />
        <Fact
          label="Hospital number"
          value={data.hospital_no ?? "None"}
          mono={!!data.hospital_no}
        />
        <Fact label="Email" value={data.email ?? "Not given"} />
        <Fact label="Address" value={data.address ?? "Not given"} />
        <Fact label="Registered" value={formatDate(data.created_at, timezone)} />
      </dl>

      {canEdit && (
        <div className="border-t border-hairline pt-8">
          <CorrectDetails lab={lab} patient={data} today={labToday(timezone)} />
        </div>
      )}

      <section className="flex flex-col gap-3">
        <h2 className="text-title font-medium">Requests</h2>
        <p className="border-y border-hairline py-10 text-body-lg text-ink-secondary">
          No requests yet.
        </p>
      </section>
    </div>
  );
}

function Fact({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex flex-col gap-1 border-b border-hairline pb-4">
      <dt className="text-caption text-ink-muted">{label}</dt>
      <dd className={mono ? "font-mono text-body-lg" : "text-body-lg"}>{value}</dd>
    </div>
  );
}

const correctionSchema = z.object({
  surname: z.string().trim().min(1, "Enter the surname.").max(100),
  other_names: z.string().trim().min(1, "Enter the other names.").max(200),
  sex: z.enum(["M", "F"]),
  date_of_birth: z.string().regex(/^\d{4}-\d{2}-\d{2}$/, "Enter the date of birth."),
  phone: z.string().trim().max(30),
  hospital_no: z.string().trim().max(40),
  email: z.string().trim().max(254),
  address: z.string().trim().max(500),
});
type CorrectionValues = z.infer<typeof correctionSchema>;

/** Corrections are audited with before and after; a new birth date is a real one. */
function CorrectDetails({ lab, patient, today }: { lab: string; patient: Patient; today: string }) {
  const [open, setOpen] = useState(false);
  const update = useUpdatePatient(lab, patient.id);
  const [formError, setFormError] = useState<string | null>(null);
  const initial: CorrectionValues = {
    surname: patient.surname,
    other_names: patient.other_names,
    sex: patient.sex,
    date_of_birth: patient.date_of_birth,
    phone: patient.phone ? formatPhone(patient.phone) : "",
    hospital_no: patient.hospital_no ?? "",
    email: patient.email ?? "",
    address: patient.address ?? "",
  };
  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<CorrectionValues>({
    resolver: zodResolver(correctionSchema),
    mode: "onSubmit",
    values: initial,
  });

  function close(next: boolean) {
    setOpen(next);
    if (!next) {
      reset();
      setFormError(null);
    }
  }

  async function onSubmit(values: CorrectionValues) {
    setFormError(null);
    // Only what changed is sent, so the audit entry says exactly what was corrected.
    const changes: PatientChanges = {};
    const keys = Object.keys(values) as (keyof CorrectionValues)[];
    for (const key of keys) {
      if (values[key] !== initial[key]) {
        (changes as Record<string, string | null>)[key] = values[key] === "" ? null : values[key];
      }
    }
    if (Object.keys(changes).length === 0) {
      close(false);
      return;
    }
    try {
      await update.mutateAsync({ changes, key: newIdempotencyKey() });
      close(false);
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.field && apiError.field in initial) {
        setError(apiError.field as keyof CorrectionValues, { message: apiError.message });
      } else {
        setFormError(apiError.message);
      }
    }
  }

  return (
    <>
      <Button variant="link" onClick={() => setOpen(true)}>
        Correct details
      </Button>
      <Modal
        open={open}
        onOpenChange={close}
        title="Correct details"
        description="Every correction is kept in the audit log with the old and new values. A new date of birth replaces an estimated one."
      >
        <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-5">
          <FormError message={formError} />
          <Field label="Surname" error={errors.surname?.message}>
            <Input autoComplete="off" {...register("surname")} />
          </Field>
          <Field label="Other names" error={errors.other_names?.message}>
            <Input autoComplete="off" {...register("other_names")} />
          </Field>
          <div className="grid gap-5 sm:grid-cols-2">
            <Field label="Sex">
              <Select {...register("sex")}>
                <option value="F">Female</option>
                <option value="M">Male</option>
              </Select>
            </Field>
            <Field label="Date of birth" error={errors.date_of_birth?.message}>
              <Input type="date" max={today} {...register("date_of_birth")} />
            </Field>
          </div>
          <Field label="Phone" optional error={errors.phone?.message}>
            <Input type="tel" autoComplete="off" {...register("phone")} />
          </Field>
          <Field label="Hospital number" optional error={errors.hospital_no?.message}>
            <Input autoComplete="off" mono {...register("hospital_no")} />
          </Field>
          <Field label="Email" optional error={errors.email?.message}>
            <Input type="email" autoComplete="off" {...register("email")} />
          </Field>
          <Field label="Address" optional>
            <Textarea rows={2} {...register("address")} />
          </Field>
          <div className="flex items-center gap-6">
            <Button type="submit" size="lg" pending={isSubmitting} pendingLabel="Saving…">
              Save corrections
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

function ProfileSkeleton() {
  return (
    <SkeletonGroup label="Loading patient">
      <div className="flex max-w-4xl flex-col gap-8">
        <Skeleton className="h-10 w-80" />
        <Skeleton className="h-5 w-40" />
        <div className="grid gap-6 sm:grid-cols-2">
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      </div>
    </SkeletonGroup>
  );
}
