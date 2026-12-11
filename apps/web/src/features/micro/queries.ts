"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getLists, getSheet } from "./api";

export const microKeys = { lists: (lab: string) => ["lab", lab, "micro", "lists"] as const };

export function useMicroLists(lab: string) {
  return useQuery({
    queryKey: microKeys.lists(lab),
    queryFn: () => getLists(lab),
    staleTime: 60_000,
  });
}

/** Any change to the lists: run it, then read the lists again. */
export function useListChange<V, R>(lab: string, run: (value: V) => Promise<R>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: microKeys.lists(lab) }),
  });
}

export const sheetKeys = {
  sheet: (lab: string, sampleId: string) => ["lab", lab, "micro", "sheet", sampleId] as const,
};

export function useMicroSheet(lab: string, sampleId: string) {
  return useQuery({
    queryKey: sheetKeys.sheet(lab, sampleId),
    queryFn: () => getSheet(lab, sampleId),
  });
}
