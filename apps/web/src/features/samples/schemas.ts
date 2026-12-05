import { z } from "zod";

const section = z.enum(["chem_path", "haematology", "microbiology"]);

export const sampleStatus = z.enum([
  "awaiting_collection",
  "collected",
  "received",
  "rejected",
  "in_progress",
  "resulted",
  "released",
]);
export type SampleStatus = z.infer<typeof sampleStatus>;

export const rejectionReasons = {
  haemolysed: "Haemolysed",
  clotted: "Clotted",
  insufficient: "Insufficient volume",
  wrong_container: "Wrong container",
  unlabelled: "Unlabelled or mislabelled",
  other: "Other",
} as const;
export type RejectionReason = keyof typeof rejectionReasons;

/** app/modules/samples/schemas.py. Patient details only ever arrive in this body. */
export const sampleSchema = z.object({
  id: z.uuid(),
  barcode: z.string(),
  section,
  specimen_name: z.string(),
  container: z.string(),
  status: sampleStatus,
  tests: z.array(z.string()),
  collected_at: z.string().nullable(),
  received_at: z.string().nullable(),
  rejected_at: z.string().nullable(),
  rejection_reason: z.string().nullable(),
  due_at: z.string().nullable(),
  recollection_of: z.string().nullable(),
  recollection: z.string().nullable(),
  request: z.object({
    id: z.uuid(),
    lab_no: z.string(),
    priority: z.enum(["routine", "stat"]),
    created_at: z.string(),
    clinical_details: z.string().nullable(),
  }),
  patient: z.object({
    name: z.string(),
    sex: z.enum(["M", "F"]),
    date_of_birth: z.string(),
    dob_estimated: z.boolean(),
  }),
});
export type Sample = z.infer<typeof sampleSchema>;

export const statusLabels: Record<SampleStatus, string> = {
  awaiting_collection: "Awaiting collection",
  collected: "Collected",
  received: "Received",
  rejected: "Rejected",
  in_progress: "In progress",
  resulted: "Resulted",
  released: "Released",
};

/** A scanned or typed barcode, as the database stores it. */
export const BARCODE = /^[0-9]{6}-[0-9]{4}-[A-Z]{2}[0-9]{1,2}$/;
export const cleanBarcode = (value: string) => value.trim().toUpperCase();

/** GET /v1/samples/worklist (decision 036). Patient details only in this body. */
export const worklistSchema = z.object({
  section,
  items: z.array(
    z.object({
      id: z.uuid(),
      barcode: z.string(),
      status: sampleStatus,
      is_stat: z.boolean(),
      specimen_name: z.string(),
      tests: z.array(z.string()),
      received_at: z.string().nullable(),
      due_at: z.string().nullable(),
      lab_no: z.string(),
      patient_name: z.string(),
      sex: z.enum(["M", "F"]),
      date_of_birth: z.string(),
      dob_estimated: z.boolean(),
      sent_back: z.string().nullable().optional(),
    }),
  ),
  truncated: z.boolean(),
});
export type Worklist = z.infer<typeof worklistSchema>;
export type Section = z.infer<typeof section>;
