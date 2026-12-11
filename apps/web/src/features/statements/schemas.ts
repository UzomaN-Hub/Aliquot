import { z } from "zod";

/** app/modules/statements/schemas.py (decision 060). */
const section = z.enum(["chem_path", "haematology", "microbiology"]);

export const statementSchema = z.object({
  id: z.string(),
  kind: z.enum(["summary", "detailed"]),
  period_from: z.string(),
  period_to: z.string(),
  sections: z.array(section),
  status: z.enum(["pending", "ready", "failed"]),
  requested_by: z.string(),
  requested_at: z.string(),
  ready_at: z.string().nullable(),
});
export type Statement = z.infer<typeof statementSchema>;

const count = z.number().int();

export const statementDataSchema = z.object({
  kind: z.enum(["summary", "detailed"]),
  period_from: z.string(),
  period_to: z.string(),
  totals: z.object({
    patients: z.number().int(),
    requests: z.number().int(),
    received: z.number().int(),
    rejected: z.number().int(),
    released: z.number().int(),
    tests_released: z.number().int(),
    criticals: z.number().int(),
  }),
  sections: z.array(
    z.object({
      section,
      name: z.string(),
      received: z.number().int(),
      rejected: z.number().int(),
      released: z.number().int(),
      rejections: z.array(z.object({ reason: z.string(), count })),
      tests: z.array(z.object({ code: z.string(), count })),
      median_turnaround_hours: z.number().nullable(),
      criticals: z.array(z.object({ parameter: z.string(), count })),
      criticals_acknowledged: z.number().int(),
    }),
  ),
  lines: z
    .array(
      z.object({
        at: z.string().nullable(),
        lab_no: z.string(),
        barcode: z.string(),
        patient: z.string(),
        sex: z.string(),
        age: z.string(),
        section: z.string(),
        tests: z.array(z.string()),
        clinical_details: z.string().nullable(),
        outcome: z.string(),
        criticals: z.array(z.string()),
      }),
    )
    .optional(),
});
export type StatementData = z.infer<typeof statementDataSchema>;

export const statementViewSchema = statementSchema.extend({
  data: statementDataSchema.nullable(),
  viewer: z.string(),
  viewed_at: z.string(),
});
export type StatementView = z.infer<typeof statementViewSchema>;

export const codeField = z
  .string()
  .trim()
  .regex(/^\d{6}$/, "Enter the 6-digit code from your authenticator app.");
