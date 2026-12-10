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
