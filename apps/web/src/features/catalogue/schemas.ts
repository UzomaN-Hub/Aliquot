import { z } from "zod";

const section = z.enum(["chem_path", "haematology", "microbiology"]);
const sex = z.enum(["M", "F", "any"]);
export type RangeSex = z.infer<typeof sex>;

/** app/modules/catalogue/schemas.py */
export const testSummarySchema = z.object({
  id: z.uuid(),
  section,
  code: z.string(),
  name: z.string(),
  specimen: z.string(),
  price_kobo: z.number().int().nullable(),
  tat_minutes: z.number().int(),
  active: z.boolean(),
  parameter_count: z.number().int(),
});
export type TestSummary = z.infer<typeof testSummarySchema>;

export const rangeSchema = z.object({
  sex,
  age_min_days: z.number().int(),
  age_max_days: z.number().int().nullable(),
  low: z.number().nullable(),
  high: z.number().nullable(),
  critical_low: z.number().nullable(),
  critical_high: z.number().nullable(),
});
export type Range = z.infer<typeof rangeSchema>;

export const parameterSchema = z.object({
  id: z.uuid(),
  code: z.string(),
  name: z.string(),
  unit: z.string().nullable(),
  decimals: z.number().int(),
  value_type: z.enum(["numeric", "text", "choice"]),
  formula: z.string().nullable(),
  ranges: z.array(rangeSchema),
});
export type Parameter = z.infer<typeof parameterSchema>;

export const testDetailSchema = testSummarySchema.extend({
  container: z.string(),
  parameters: z.array(parameterSchema),
});
export type TestDetail = z.infer<typeof testDetailSchema>;

export const defaultsLoadedSchema = z.object({
  added: z.array(z.string()),
  already_there: z.array(z.string()),
});

export const formulaLabels: Record<string, string> = {
  anion_gap: "Calculated: Na − (Cl + HCO₃)",
  egfr_ckd_epi_2021: "Calculated: CKD-EPI 2021, from creatinine, age and sex",
  ldl_friedewald: "Calculated: Friedewald (TC − HDL − TG ÷ 2.2), only when TG < 4.5 mmol/L",
};

// ── Forms ────────────────────────────────────────────────────────────────
const optionalNumber = z
  .string()
  .trim()
  .refine((v) => v === "" || /^-?\d+(\.\d{1,4})?$/.test(v), "Use a number, up to 4 decimals.");

export const rangeRowSchema = z.object({
  sex,
  from: z
    .string()
    .trim()
    .regex(/^\d{1,5}$/, "Whole number."),
  fromUnit: z.enum(["days", "months", "years"]),
  to: z
    .string()
    .trim()
    .refine(
      (v) => v === "" || /^\d{1,5}$/.test(v),
      "Whole number, or leave empty for no upper age.",
    ),
  toUnit: z.enum(["days", "months", "years"]),
  low: optionalNumber,
  high: optionalNumber,
  critical_low: optionalNumber,
  critical_high: optionalNumber,
});
export type RangeRow = z.infer<typeof rangeRowSchema>;
export const rangesFormSchema = z.object({ rows: z.array(rangeRowSchema).max(20) });
export type RangesForm = z.infer<typeof rangesFormSchema>;

export const testFormSchema = z.object({
  name: z.string().trim().min(1, "Enter the test's name.").max(200),
  price: z
    .string()
    .trim()
    .refine(
      (v) => v === "" || /^₦?\s*[\d,]{1,12}(\.\d{1,2})?$/.test(v),
      "Enter an amount in naira, like 2500 or 2,500.50.",
    ),
  tat_minutes: z
    .string()
    .trim()
    .regex(/^\d{1,5}$/, "Enter the turnaround time in minutes.")
    .refine((v) => Number(v) >= 1 && Number(v) <= 43200, "Between 1 minute and 30 days."),
  active: z.boolean(),
});
export type TestForm = z.infer<typeof testFormSchema>;

export const parameterFormSchema = z.object({
  name: z.string().trim().min(1, "Enter the field's name.").max(200),
  unit: z.string().trim().max(30),
  decimals: z.string().regex(/^[0-4]$/, "Between 0 and 4."),
});
export type ParameterForm = z.infer<typeof parameterFormSchema>;
