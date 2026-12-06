"use client";

import { useQuery } from "@tanstack/react-query";

import { fetchReportPdf, listReports } from "./api";

export const reportKeys = {
  forSample: (lab: string, sampleId: string) => ["lab", lab, "reports", sampleId] as const,
};

/** While the worker is still making a report, look again every 5 seconds. */
export function useSampleReports(lab: string, sampleId: string, enabled: boolean) {
  return useQuery({
    queryKey: reportKeys.forSample(lab, sampleId),
    queryFn: () => listReports(lab, sampleId),
    enabled,
    refetchInterval: (query) => (query.state.data?.pending ? 5_000 : false),
  });
}

/** The PDF as a Blob, never kept: each opening is audited, so no cache (gcTime 0). */
export function useReportPdf(lab: string, reportId: string) {
  return useQuery({
    queryKey: ["lab", lab, "report-pdf", reportId],
    queryFn: () => fetchReportPdf(lab, reportId),
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
  });
}
