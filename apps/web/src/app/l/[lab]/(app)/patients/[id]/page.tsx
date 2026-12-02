import type { Metadata } from "next";
import { Suspense } from "react";

import { PatientProfile } from "@/features/patients/components/patient-profile";

export const metadata: Metadata = { title: "Patient" };

/** PAGES.md 14. The id is runtime data (Cache Components): resolved behind Suspense. */
export default function PatientPage({ params }: PageProps<"/l/[lab]/patients/[id]">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <PatientProfile id={id} />
      ))}
    </Suspense>
  );
}
