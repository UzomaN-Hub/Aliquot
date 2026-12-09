import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import { auditPageSchema, type AuditFilters } from "./schemas";

/** Filters are an area, dates, a staff id or a barcode: never patient data. */
export const browseAudit = (lab: string, filters: AuditFilters, cursor: string | null) => {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(filters)) {
    if (value) params.set(key, value);
  }
  if (cursor) params.set("cursor", cursor);
  const query = params.toString();
  return withLabToken(lab, (token) =>
    apiRequest(`/audit${query ? `?${query}` : ""}`, auditPageSchema, { accessToken: token }),
  );
};
