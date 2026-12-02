"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { formatAge, formatPhone, fullName, labToday } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import { usePatientSearch } from "../queries";
import type { Patient } from "../schemas";

/** Waits until typing pauses, so a search isn't sent for every letter. */
function useDebounced(value: string, ms: number): string {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return debounced;
}

/**
 * Patients (PAGES.md 12): one box for name, phone or hospital number. The search
 * text stays in this page's memory: never in the address bar (decision 029).
 */
export function PatientSearch() {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const canRegister = session?.user.roles.includes("front_desk") ?? false;
  const [text, setText] = useState("");
  const query = useDebounced(text, 300);
  const searching = query.trim().length >= 2;
  const results = usePatientSearch(lab, query);
  const today = labToday(session?.lab.timezone ?? "Africa/Lagos");

  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div className="flex flex-col gap-1">
          <p className="text-body text-ink-muted">{session?.lab.name}</p>
          <h1 className="text-display font-medium">Patients</h1>
        </div>
        {canRegister && (
          <Button asChild>
            <Link href={`/l/${lab}/patients/new`}>Register a patient</Link>
          </Button>
        )}
      </div>

      <form role="search" onSubmit={(event) => event.preventDefault()} className="max-w-2xl">
        <Field label="Find a patient" hint="Name, phone or hospital number. Spelling can be rough.">
          <Input
            type="search"
            size="lg"
            autoComplete="off"
            spellCheck={false}
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
        </Field>
      </form>

      <div className="flex flex-col gap-3">
        <h2 className="text-caption text-ink-muted" aria-live="polite">
          {searching ? `Matches for "${query.trim()}"` : "Recently registered or updated"}
        </h2>
        {results.isPending && <ResultsSkeleton />}
        {results.isError && (
          <div className="flex flex-col items-start gap-3">
            <FormError message={results.error.message} />
            <Button variant="link" onClick={() => void results.refetch()}>
              Try again
            </Button>
          </div>
        )}
        {results.isSuccess && results.data.length === 0 && (
          <div className="flex flex-col items-start gap-3 border-y border-hairline py-12">
            <p className="text-body-lg text-ink-secondary">
              {searching
                ? "No patient matches. Check the spelling or try the phone number."
                : "No patients yet."}
            </p>
            {canRegister && (
              <Button variant="link" asChild>
                <Link href={`/l/${lab}/patients/new`}>Register a new patient</Link>
              </Button>
            )}
          </div>
        )}
        {results.isSuccess && results.data.length > 0 && (
          <PatientTable lab={lab} patients={results.data} today={today} />
        )}
      </div>
    </div>
  );
}

export function PatientTable({
  lab,
  patients,
  today,
}: {
  lab: string;
  patients: Patient[];
  today: string;
}) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[720px] border-collapse text-left text-body">
        <thead>
          <tr className="border-b border-hairline text-caption text-ink-muted">
            <th scope="col" className="py-3 pr-6 font-normal">
              Patient
            </th>
            <th scope="col" className="py-3 pr-6 font-normal">
              Sex, age
            </th>
            <th scope="col" className="py-3 pr-6 font-normal">
              Phone
            </th>
            <th scope="col" className="py-3 font-normal">
              Hospital no.
            </th>
          </tr>
        </thead>
        <tbody className="stagger">
          {patients.map((patient) => (
            <tr
              key={patient.id}
              className="border-b border-hairline transition-colors hover:bg-hover"
            >
              <td className="py-3 pr-6">
                <Link
                  href={`/l/${lab}/patients/${patient.id}`}
                  className="font-medium underline decoration-transparent underline-offset-4 hover:decoration-ink-faint"
                >
                  {fullName(patient)}
                </Link>
              </td>
              <td className="pr-6">
                {patient.sex}, {formatAge(patient.date_of_birth, today)}
                {patient.dob_estimated && <span className="text-ink-muted"> (est.)</span>}
              </td>
              <td className="pr-6 font-mono">{formatPhone(patient.phone)}</td>
              <td className="font-mono">{patient.hospital_no ?? ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function ResultsSkeleton() {
  return (
    <SkeletonGroup label="Loading patients">
      <div className="flex flex-col">
        {Array.from({ length: 4 }, (_, i) => (
          <div key={i} className="flex h-12 items-center gap-6 border-b border-hairline">
            <Skeleton className="h-4 w-56" />
            <Skeleton className="h-4 w-16" />
            <Skeleton className="h-4 w-28" />
          </div>
        ))}
      </div>
    </SkeletonGroup>
  );
}
