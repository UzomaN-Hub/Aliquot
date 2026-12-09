"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { acknowledgeAlert, listAlerts } from "./api";

export const alertKeys = { all: (lab: string) => ["lab", lab, "alerts"] as const };

/**
 * Open and recent critical alerts. Looked at again every 30 seconds, so a new or
 * escalated alert reaches the banner without a reload.
 */
export function useAlerts(lab: string, enabled = true) {
  return useQuery({
    queryKey: alertKeys.all(lab),
    queryFn: () => listAlerts(lab),
    enabled,
    refetchInterval: 30_000,
    staleTime: 10_000,
  });
}

export function useAcknowledge(lab: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, how }: { id: string; how: string }) =>
      acknowledgeAlert(lab, id, how, crypto.randomUUID()),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: alertKeys.all(lab) }),
  });
}
