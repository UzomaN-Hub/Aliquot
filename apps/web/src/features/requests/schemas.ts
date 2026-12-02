import { z } from "zod";

import { sampleStatus } from "@/features/samples/schemas";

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
  containers: z.array(
    z.object({
      id: z.uuid(),
      barcode: z.string(),
      section,
      specimen_name: z.string(),
      container: z.string(),
      status: sampleStatus,
      tests: z.array(z.string()),
      collected_at: z.string().nullable(),
      rejection_reason: z.string().nullable(),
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

/** GET /v1/requests/{id}/labels (decision 033). Patient details only in this body. */
export const labelsSchema = z.object({
  lab_no: z.string(),
  priority: z.enum(["routine", "stat"]),
  created_at: z.string(),
  patient_name: z.string(),
  sex: z.enum(["M", "F"]),
  date_of_birth: z.string(),
  dob_estimated: z.boolean(),
  hospital_no: z.string().nullable(),
  labels: z.array(
    z.object({
      barcode: z.string(),
      // Only our own SVG data URI is accepted as an image source.
      barcode_image: z.string().startsWith("data:image/svg+xml"),
      section,
      specimen_name: z.string(),
      container: z.string(),
      tests: z.array(z.string()),
    }),
  ),
});
export type Labels = z.infer<typeof labelsSchema>;
