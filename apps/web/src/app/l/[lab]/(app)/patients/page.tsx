import type { Metadata } from "next";

import { PatientSearch } from "@/features/patients/components/patient-search";

export const metadata: Metadata = { title: "Patients" };

/** PAGES.md 12. The search text never enters the URL (decision 029). */
export default function PatientsPage() {
  return <PatientSearch />;
}
