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
  choices: z.array(z.string()).nullable().optional(),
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

// ── Labs add their own tests (decision 032) ─────────────────────────────
export const specimenSchema = z.object({
  id: z.uuid(),
  code: z.string(),
  name: z.string(),
  container: z.string(),
});
export type Specimen = z.infer<typeof specimenSchema>;

export type NewParameterBody = {
  code: string;
  name: string;
  unit?: string;
  decimals?: number;
  value_type: "numeric" | "text" | "choice";
  choices?: string[];
};

export type AddTestBody = {
  section: "chem_path" | "haematology" | "microbiology";
  code: string;
  name: string;
  specimen_type_id?: string;
  new_specimen?: { name: string; container: string };
  tat_minutes: number;
  price_kobo?: number;
  parameters: NewParameterBody[];
};

const CODE = /^[A-Za-z0-9_]{1,20}$/;
const codeField = (what: string) =>
  z.string().trim().regex(CODE, `Give the ${what} a short code: letters, numbers or _.`);

export const parameterRowSchema = z
  .object({
    code: codeField("result field"),
    name: z.string().trim().min(1, "Name the result field.").max(200),
    value_type: z.enum(["numeric", "text", "choice"]),
    unit: z.string().trim().max(30),
    decimals: z.string().regex(/^[0-4]$/, "0 to 4."),
    choices: z.string().trim(),
  })
  .superRefine((row, ctx) => {
    if (row.value_type === "choice") {
      const answers = row.choices
        .split(",")
        .map((a) => a.trim())
        .filter(Boolean);
      if (answers.length < 2 || new Set(answers).size !== answers.length) {
        ctx.addIssue({
          code: "custom",
          path: ["choices"],
          message: "List at least two different answers, separated by commas.",
        });
      }
    }
  });
export type ParameterRow = z.infer<typeof parameterRowSchema>;

export function toParameterBody(row: ParameterRow): NewParameterBody {
  if (row.value_type === "choice") {
    return {
      code: row.code,
      name: row.name,
      value_type: "choice",
      choices: row.choices
        .split(",")
        .map((a) => a.trim())
        .filter(Boolean),
    };
  }
  if (row.value_type === "text") return { code: row.code, name: row.name, value_type: "text" };
  return {
    code: row.code,
    name: row.name,
    value_type: "numeric",
    decimals: Number(row.decimals),
    ...(row.unit && { unit: row.unit }),
  };
}

export const emptyParameterRow: ParameterRow = {
  code: "",
  name: "",
  value_type: "numeric",
  unit: "",
  decimals: "0",
  choices: "",
};

export const addTestSchema = z
  .object({
    section: z.string().refine((v) => v !== "", "Choose the section."),
    code: codeField("test"),
    name: z.string().trim().min(1, "Name the test.").max(200),
    specimen: z.string().refine((v) => v !== "", "Choose the specimen, or add a new one."),
    specimen_name: z.string().trim().max(100),
    specimen_container: z.string().trim().max(100),
    tat_minutes: z
      .string()
      .trim()
      .regex(/^\d{1,5}$/, "Turnaround in minutes.")
      .refine((v) => Number(v) >= 1 && Number(v) <= 43200, "Between 1 minute and 30 days."),
    price: z
      .string()
      .trim()
      .refine(
        (v) => v === "" || /^₦?\s*[\d,]{1,12}(\.\d{1,2})?$/.test(v),
        "An amount in naira, like 2500. Or leave it empty to set it later.",
      ),
    parameters: z.array(parameterRowSchema).min(1, "Add at least one result field."),
  })
  .superRefine((values, ctx) => {
    if (values.specimen === "new") {
      if (!values.specimen_name) {
        ctx.addIssue({ code: "custom", path: ["specimen_name"], message: "Name the specimen." });
      }
      if (!values.specimen_container) {
        ctx.addIssue({
          code: "custom",
          path: ["specimen_container"],
          message: "Name the container.",
        });
      }
    }
  });
export type AddTestForm = z.input<typeof addTestSchema>;
