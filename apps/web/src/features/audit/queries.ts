"use client";

import { useInfiniteQuery } from "@tanstack/react-query";

import { browseAudit } from "./api";
import type { AuditFilters } from "./schemas";

/** Newest first, 50 at a time; "Load more" asks for the next page (keyset cursor). */
export function useAuditLog(lab: string, filters: AuditFilters) {
  return useInfiniteQuery({
    queryKey: ["lab", lab, "audit", filters],
    queryFn: ({ pageParam }) => browseAudit(lab, filters, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (last) => last.next_cursor,
    staleTime: 15_000,
  });
}
