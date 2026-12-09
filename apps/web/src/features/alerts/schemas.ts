import { z } from "zod";

export const alertSchema = z.object({
  id: z.string(),
  sample_id: z.string(),
  barcode: z.string(),
  section: z.enum(["chem_path", "haematology", "microbiology"]),
  lab_no: z.string(),
  patient_name: z.string(),
  parameter: z.string(),
  value: z.string(),
  unit: z.string().nullable(),
  flag: z.string(),
  doctor: z
    .object({ name: z.string(), phone: z.string().nullable(), facility: z.string().nullable() })
    .nullable(),
  status: z.enum(["open", "acknowledged", "withdrawn"]),
  level: z.number().int(),
  raised_at: z.string(),
  next_escalation_at: z.string().nullable(),
  acknowledged_at: z.string().nullable(),
  acknowledged_by: z.string().nullable(),
  acknowledged_how: z.string().nullable(),
});

export const alertsSchema = z.object({
  open: z.array(alertSchema),
  recent: z.array(alertSchema),
  needs_you: z.number().int(),
});

export type Alert = z.infer<typeof alertSchema>;
export type Alerts = z.infer<typeof alertsSchema>;

/** Who an open alert has reached (FLOWS §6). */
export const levelLabels: Record<number, string> = {
  1: "With the requesting doctor",
  2: "With the Chief Scientists",
  3: "With the Manager",
};
