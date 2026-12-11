"use client";

import { useQuery } from "@tanstack/react-query";

import { listStatements, viewStatement } from "./api";

export const statementKeys = {
  list: (lab: string) => ["lab", lab, "statements"] as const,
  one: (lab: string, id: string) => ["lab", lab, "statements", id] as const,
};

/** While any statement is still being made, look again every few seconds. */
export function useStatements(lab: string) {
  return useQuery({
    queryKey: statementKeys.list(lab),
    queryFn: () => listStatements(lab),
    refetchInterval: (query) =>
      query.state.data?.some((s) => s.status === "pending") ? 4_000 : false,
  });
}

export function useStatement(lab: string, id: string) {
  return useQuery({
    queryKey: statementKeys.one(lab, id),
    queryFn: () => viewStatement(lab, id),
    // No caching: each opening is audited, and nothing is kept once the page closes.
    gcTime: 0,
    refetchOnWindowFocus: false,
    refetchInterval: (query) => (query.state.data?.status === "pending" ? 4_000 : false),
  });
}
