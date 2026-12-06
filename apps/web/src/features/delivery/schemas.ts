import { z } from "zod";

export const reportSchema = z.object({
  id: z.string(),
  version: z.number().int(),
  kind: z.enum(["preliminary", "final", "amended"]),
  generated_at: z.string(),
});

/** A sample's report PDFs, newest first (decision 041). */
export const sampleReportsSchema = z.object({
  items: z.array(reportSchema),
  pending: z.boolean(),
  failed: z.boolean(),
});

export type Report = z.infer<typeof reportSchema>;
export type SampleReports = z.infer<typeof sampleReportsSchema>;
