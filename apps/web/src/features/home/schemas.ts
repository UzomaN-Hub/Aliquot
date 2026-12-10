import { z } from "zod";

const section = z.enum(["chem_path", "haematology", "microbiology"]);

/** app/modules/home/schemas.py (PAGES 9, decision 053). */
export const frontDeskHomeSchema = z.object({
  ready: z.array(
    z.object({
      sample_id: z.string(),
      barcode: z.string(),
      request_id: z.string(),
      lab_no: z.string(),
      patient_name: z.string(),
      has_phone: z.boolean(),
      section,
      tests: z.array(z.string()),
      released_at: z.string(),
      link_made_at: z.string().nullable(),
    }),
  ),
  to_collect: z.array(
    z.object({
      sample_id: z.string(),
      barcode: z.string(),
      request_id: z.string(),
      lab_no: z.string(),
      patient_name: z.string(),
      section,
      tests: z.array(z.string()),
      since: z.string(),
    }),
  ),
  to_pay: z.array(
    z.object({
      request_id: z.string(),
      lab_no: z.string(),
      patient_name: z.string(),
      amount_kobo: z.number().int(),
      since: z.string(),
    }),
  ),
  ready_days: z.number().int(),
});
export type FrontDeskHome = z.infer<typeof frontDeskHomeSchema>;

/** Your sections at the bench (decision 054). `to_verify` only for Chief Scientists. */
export const benchHomeSchema = z.object({
  sections: z.array(
    z.object({
      section,
      waiting: z.number().int(),
      overdue: z.number().int(),
      stat: z.number().int(),
      to_verify: z.number().int().nullable(),
    }),
  ),
});
export type BenchHome = z.infer<typeof benchHomeSchema>;

/** The Manager's figures for today, from the lab's midnight (decision 054). */
export const todaySchema = z.object({
  since: z.string(),
  requests: z.number().int(),
  received: z.number().int(),
  released: z.number().int(),
  rejected: z.number().int(),
  paid_kobo: z.number().int(),
});
export type Today = z.infer<typeof todaySchema>;
