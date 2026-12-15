import { z } from "zod";

const lab = z.object({ name: z.string(), phone: z.string().nullable() });

/** Before the phone check: the lab, never the patient (decision 043). */
export const linkStateSchema = z.object({
  lab,
  state: z.enum(["ready", "expired", "replaced", "locked", "blocked", "unavailable"]),
  locked_until: z.string().nullable().optional().default(null),
});

const row = z.object({
  name: z.string(),
  value: z.string(),
  flag: z.string(),
  unit: z.string(),
  range: z.string(),
  calculated: z.boolean(),
  was: z.string().nullable(),
});

export const publicResultSchema = z.object({
  lab,
  lab_address: z.string().nullable(),
  section: z.string(),
  patient_name: z.string(),
  sex: z.string(),
  age: z.string(),
  barcode: z.string(),
  collected_at: z.string().nullable(),
  released_at: z.string().nullable(),
  amended: z.boolean(),
  reasons: z.array(z.string()),
  tests: z.array(z.object({ name: z.string(), rows: z.array(row) })),
  report_ready: z.boolean(),
});

export const linkOpenedSchema = z.object({ grant: z.string(), result: publicResultSchema });

export const patientLinkSchema = z.object({
  url: z.string(),
  expires_at: z.string(),
  // Decision 061: sent from the lab's own WhatsApp.
  phone: z.string().nullable().default(null),
  message: z.string().default(""),
});

export const digitsSchema = z.object({
  digits: z.string().regex(/^[0-9]{4}$/, "Enter the last 4 digits of your phone number."),
});

export type LinkState = z.infer<typeof linkStateSchema>;
export type PublicResult = z.infer<typeof publicResultSchema>;
export type LinkOpened = z.infer<typeof linkOpenedSchema>;
export type PatientLink = z.infer<typeof patientLinkSchema>;
