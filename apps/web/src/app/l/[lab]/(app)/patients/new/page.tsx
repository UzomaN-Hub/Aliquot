import type { Metadata } from "next";

import { RegisterPatient } from "@/features/patients/components/register-patient";

export const metadata: Metadata = { title: "Register a patient" };

/** PAGES.md 13. Front Desk only (the API refuses others). */
export default function RegisterPatientPage() {
  return <RegisterPatient />;
}
