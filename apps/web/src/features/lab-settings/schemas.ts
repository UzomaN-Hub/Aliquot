import { z } from "zod";

export const signatorySchema = z.object({
  name: z.string().trim().min(2, "Enter the name.").max(100),
  title: z.string().trim().min(2, "Enter their title.").max(120),
});

export const labSettingsSchema = z.object({
  name: z.string(),
  slug: z.string(),
  timezone: z.string(),
  legal_name: z.string().nullable(),
  address: z.string().nullable(),
  phone: z.string().nullable(),
  email: z.string().nullable(),
  has_logo: z.boolean(),
  logo_version: z.string().nullable(),
  signatories: z.array(signatorySchema),
  link_expiry_hours: z.number().int(),
  escalation_minutes: z.number().int(),
});

export type LabSettings = z.infer<typeof labSettingsSchema>;
export type Signatory = z.infer<typeof signatorySchema>;

/** The form: numbers are typed as text and checked as whole numbers in range. */
const wholeIn = (min: number, max: number, unit: string) =>
  z
    .string()
    .trim()
    .regex(/^[0-9]+$/, `Whole ${unit} only.`)
    .refine((v) => Number(v) >= min && Number(v) <= max, `Between ${min} and ${max} ${unit}.`);

export const settingsFormSchema = z.object({
  legal_name: z.string().max(200),
  address: z.string().max(300),
  phone: z.string().max(40),
  email: z.union([z.literal(""), z.email("Enter a valid email.")]),
  link_expiry_hours: wholeIn(1, 168, "hours"),
  escalation_minutes: wholeIn(5, 120, "minutes"),
});

export type SettingsForm = z.infer<typeof settingsFormSchema>;
