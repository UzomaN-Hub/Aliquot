"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Checkbox, Select } from "@/components/ui/choice";
import { Field, Input, Textarea } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { toApiError } from "@/lib/api/client";
import { labToday } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import { findDuplicates, type RegisterBody } from "../api";
import { newIdempotencyKey, useRegisterPatient } from "../queries";
import {
  registerSchema,
  toRegisterBody,
  type Patient,
  type RegisterInput,
  type RegisterValues,
} from "../schemas";
import { PatientTable } from "./patient-search";

/**
 * Register a patient (PAGES.md 13, FLOWS §3). If the API says this may be someone the
 * lab already has, the matches are shown: open one, or confirm it's a new person.
 */
export function RegisterPatient() {
  const router = useRouter();
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const today = labToday(session?.lab.timezone ?? "Africa/Lagos");
  const register = useRegisterPatient(lab);
  const [formError, setFormError] = useState<string | null>(null);
  const [matches, setMatches] = useState<{ body: RegisterBody; patients: Patient[] } | null>(null);
  const {
    register: field,
    handleSubmit,
    control,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<RegisterInput, unknown, RegisterValues>({
    resolver: zodResolver(registerSchema),
    mode: "onSubmit",
    reValidateMode: "onChange",
    defaultValues: {
      surname: "",
      other_names: "",
      sex: "",
      ageKnownOnly: false,
      date_of_birth: "",
      age_value: "",
      age_unit: "years",
      phone: "",
      hospital_no: "",
      email: "",
      address: "",
    },
  });
  const ageKnownOnly = useWatch({ control, name: "ageKnownOnly" });

  async function save(body: RegisterBody) {
    const patient = await register.mutateAsync({ body, key: newIdempotencyKey() });
    router.push(`/l/${lab}/patients/${patient.id}`);
  }

  async function onSubmit(values: RegisterValues) {
    setFormError(null);
    const body = toRegisterBody(values);
    try {
      await save(body);
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.code === "possible_duplicate") {
        setMatches({ body, patients: await findDuplicates(lab, body) });
        return;
      }
      const known = ["surname", "other_names", "date_of_birth", "phone", "hospital_no", "email"];
      if (apiError.field && known.includes(apiError.field)) {
        setError(apiError.field as keyof RegisterInput, { message: apiError.message });
      } else {
        setFormError(apiError.message);
      }
    }
  }

  async function registerAnyway() {
    if (!matches) return;
    setFormError(null);
    try {
      await save({ ...matches.body, confirm_new: true });
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  }

  if (matches) {
    return (
      <div className="flex max-w-4xl flex-col gap-8">
        <div className="flex flex-col gap-2">
          <h1 className="text-display font-medium">Is this someone you already have?</h1>
          <p className="text-body-lg text-ink-secondary">
            {matches.patients.length === 1 ? "This patient has" : "These patients have"} the same
            name and birth date, or the same phone. Open the right one to keep their history in one
            place. Only register again if this is a different person.
          </p>
        </div>
        <FormError message={formError} />
        <PatientTable lab={lab} patients={matches.patients} today={today} />
        <div className="flex flex-wrap items-center gap-6">
          <Button variant="link" onClick={() => setMatches(null)}>
            Back to the form
          </Button>
          <Button
            variant="link"
            pending={register.isPending}
            pendingLabel="Registering…"
            onClick={() => void registerAnyway()}
          >
            It&apos;s a different person: register them
          </Button>
        </div>
      </div>
    );
  }

  return (
    <div className="flex max-w-3xl flex-col gap-10">
      <div className="flex flex-col gap-2">
        <Link href={`/l/${lab}/patients`} className="text-body text-ink-muted hover:text-ink">
          ← Patients
        </Link>
        <h1 className="text-display font-medium">Register a patient</h1>
        <p className="text-body text-ink-secondary">
          Sex and age decide which reference ranges apply, so both are needed.
        </p>
      </div>

      <form noValidate onSubmit={handleSubmit(onSubmit)} className="stagger flex flex-col gap-6">
        <FormError message={formError} />
        <div className="grid gap-6 sm:grid-cols-2">
          <Field label="Surname" error={errors.surname?.message}>
            <Input autoComplete="off" {...field("surname")} />
          </Field>
          <Field label="Other names" error={errors.other_names?.message}>
            <Input autoComplete="off" {...field("other_names")} />
          </Field>
          <Field label="Sex" error={errors.sex?.message}>
            <Select {...field("sex")}>
              <option value="">Choose…</option>
              <option value="F">Female</option>
              <option value="M">Male</option>
            </Select>
          </Field>
          {ageKnownOnly ? (
            <div className="flex gap-3">
              <Field label="Age" error={errors.age_value?.message} className="flex-1">
                <Input inputMode="numeric" mono {...field("age_value")} />
              </Field>
              <Field label="In" className="w-36">
                <Select {...field("age_unit")}>
                  <option value="years">years</option>
                  <option value="months">months</option>
                  <option value="days">days</option>
                </Select>
              </Field>
            </div>
          ) : (
            <Field label="Date of birth" error={errors.date_of_birth?.message}>
              <Input type="date" max={today} {...field("date_of_birth")} />
            </Field>
          )}
        </div>
        <Checkbox
          label="Only the age is known"
          hint="We'll estimate the birth date from it and mark it as estimated."
          {...field("ageKnownOnly")}
        />
        <div className="grid gap-6 sm:grid-cols-2">
          <Field
            label="Phone"
            optional
            hint="For results by WhatsApp."
            error={errors.phone?.message}
          >
            <Input type="tel" inputMode="tel" autoComplete="off" {...field("phone")} />
          </Field>
          <Field label="Hospital number" optional error={errors.hospital_no?.message}>
            <Input autoComplete="off" mono {...field("hospital_no")} />
          </Field>
          <Field label="Email" optional error={errors.email?.message}>
            <Input type="email" autoComplete="off" {...field("email")} />
          </Field>
        </div>
        <Field label="Address" optional error={errors.address?.message}>
          <Textarea rows={2} {...field("address")} />
        </Field>
        <div className="flex items-center gap-6">
          <Button type="submit" size="lg" pending={isSubmitting} pendingLabel="Registering…">
            Register patient
          </Button>
          <Button variant="link" asChild>
            <Link href={`/l/${lab}/patients`}>Cancel</Link>
          </Button>
        </div>
      </form>
    </div>
  );
}
