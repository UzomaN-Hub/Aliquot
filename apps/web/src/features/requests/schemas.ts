import { z } from "zod";

const section = z.enum(["chem_path", "haematology", "microbiology"]);

export const doctorSchema = z.object({
  id: z.uuid(),
  name: z.string(),
  phone: z.string().nullable(),
  facility: z.string().nullable(),
  ward_or_clinic: z.string().nullable(),
});
export type Doctor = z.infer<typeof doctorSchema>;

/** app/modules/requests/schemas.py */
export const requestSchema = z.object({
  id: z.uuid(),
  lab_no: z.string(),
  patient_id: z.uuid(),
  doctor: z.object({ id: z.uuid(), name: z.string(), facility: z.string().nullable() }).nullable(),
  priority: z.enum(["routine", "stat"]),
  clinical_details: z.string().nullable(),
  amount_kobo: z.number().int(),
  payment_status: z.enum(["awaiting", "paid", "pay_later"]),
  payment_method: z.enum(["cash", "transfer", "pos"]).nullable(),
  paid_at: z.string().nullable(),
  pay_later_reason: z.string().nullable(),
  created_at: z.string(),
  items: z.array(
    z.object({
      test_id: z.uuid(),
      code: z.string(),
      name: z.string(),
      section,
      price_kobo: z.number().int(),
    }),
  ),
});
export type LabRequest = z.infer<typeof requestSchema>;

export const paymentLabels = {
  awaiting: "Awaiting payment",
  paid: "Paid",
  pay_later: "Pay later",
} as const;

export const methodLabels = { cash: "Cash", transfer: "Bank transfer", pos: "POS" } as const;

export type CreateRequestBody = {
  patient_id: string;
  doctor_id: string | null;
  priority: "routine" | "stat";
  clinical_details: string | null;
  test_ids: string[];
};
