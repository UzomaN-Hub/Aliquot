import { withLabToken } from "@/features/auth/api";
import { apiFile, apiRequest } from "@/lib/api/client";

import { sampleReportsSchema } from "./schemas";

export const listReports = (lab: string, sampleId: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/reports/sample/${sampleId}`, sampleReportsSchema, { accessToken: token }),
  );

/** The PDF itself. Every opening is recorded in the audit log by the API. */
export const fetchReportPdf = (lab: string, reportId: string) =>
  withLabToken(lab, (token) => apiFile(`/reports/${reportId}/pdf`, token));
