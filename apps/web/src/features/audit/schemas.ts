import { z } from "zod";

export const auditItemSchema = z.object({
  id: z.string(),
  at: z.string(),
  who: z.string(),
  action: z.string(),
  what: z.string(),
  entity: z.string(),
  item: z.string().nullable(),
  /** What changed, in plain sentences, written by the API (decision 052). */
  details: z.array(z.string()),
  ip: z.string().nullable(),
});

export const auditPageSchema = z.object({
  items: z.array(auditItemSchema),
  next_cursor: z.string().nullable(),
});

export type AuditItem = z.infer<typeof auditItemSchema>;
export type AuditPage = z.infer<typeof auditPageSchema>;

export type AuditArea = "results" | "samples" | "front_desk" | "staff" | "catalogue" | "statements";

export type AuditFilters = {
  area: AuditArea | "";
  date_from: string;
  date_to: string;
  person: string;
  barcode: string;
};

export const areaLabels: Record<AuditArea, string> = {
  results: "Results, reports and alerts",
  samples: "Samples",
  front_desk: "Front desk",
  staff: "Staff and sign-in",
  catalogue: "Catalogue and settings",
  statements: "Lab statements",
};
