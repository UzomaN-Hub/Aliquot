import { z } from "zod";

const flag = z.enum(["N", "H", "L", "CH", "CL", "ABN"]);
const range = z.object({
  low: z.number().nullable(),
  high: z.number().nullable(),
  critical_low: z.number().nullable(),
  critical_high: z.number().nullable(),
});

/** app/modules/results/schemas.py EntrySheet (decision 037). Patient data only here. */
export const sheetSchema = z.object({
  sample_id: z.uuid(),
  barcode: z.string(),
  section: z.enum(["chem_path", "haematology", "microbiology"]),
  status: z.string(),
  is_stat: z.boolean(),
  lab_no: z.string(),
  clinical_details: z.string().nullable(),
  received_at: z.string().nullable(),
  due_at: z.string().nullable(),
  patient: z.object({
    name: z.string(),
    sex: z.enum(["M", "F"]),
    date_of_birth: z.string(),
    dob_estimated: z.boolean(),
    age_days: z.number().int(),
    age_years: z.number().int(),
  }),
  tests: z.array(
    z.object({
      id: z.uuid(),
      code: z.string(),
      name: z.string(),
      status: z.string(),
      parameters: z.array(
        z.object({
          id: z.uuid(),
          code: z.string(),
          name: z.string(),
          unit: z.string().nullable(),
          decimals: z.number().int(),
          value_type: z.enum(["numeric", "text", "choice"]),
          choices: z.array(z.string()).nullable(),
          formula: z.string().nullable(),
          range: range.nullable(),
          range_note: z.string().nullable(),
          current: z
            .object({
              value: z.string(),
              flag: flag.nullable(),
              version: z.number().int(),
              entered_at: z.string(),
              amend_reason: z.string().nullable().optional().default(null),
              was: z.string().nullable().optional().default(null),
            })
            .nullable(),
          calc_note: z.string().nullable(),
          previous: z
            .object({
              value: z.string(),
              flag: flag.nullable(),
              unit: z.string().nullable(),
              released_at: z.string().nullable(),
            })
            .nullable()
            .optional(),
        }),
      ),
    }),
  ),
  can_edit: z.boolean(),
  can_verify: z.boolean().optional().default(false),
  can_amend: z.boolean().optional().default(false),
  amended: z.boolean().optional().default(false),
  entered_by: z.array(z.string()).optional().default([]),
  entered_at: z.string().nullable().optional().default(null),
  verified_by: z.string().nullable().optional().default(null),
  released_at: z.string().nullable().optional().default(null),
  sent_back: z.string().nullable().optional().default(null),
  amended_by: z.string().nullable().optional().default(null),
  amended_at: z.string().nullable().optional().default(null),
});
export type Sheet = z.infer<typeof sheetSchema>;
export type SheetParameter = Sheet["tests"][number]["parameters"][number];

export type SaveBody = {
  tests: { test_id: string; values: { parameter_id: string; value: string }[] }[];
};

export type AmendBody = SaveBody & { reason: string };
