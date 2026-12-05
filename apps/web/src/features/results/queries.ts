"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { getSheet, saveResults } from "./api";
import type { SaveBody } from "./schemas";

export const resultKeys = {
  sheet: (lab: string, sampleId: string) => ["lab", lab, "results", sampleId] as const,
};

export function useSheet(lab: string, sampleId: string) {
  return useQuery({
    queryKey: resultKeys.sheet(lab, sampleId),
    queryFn: () => getSheet(lab, sampleId),
    staleTime: 30_000,
  });
}

/** The server answers with the whole sheet, already rounded, flagged and calculated. */
export function useSaveResults(lab: string, sampleId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (body: SaveBody) => saveResults(lab, sampleId, body, crypto.randomUUID()),
    onSuccess: (sheet) => {
      queryClient.setQueryData(resultKeys.sheet(lab, sampleId), sheet);
      return queryClient.invalidateQueries({ queryKey: ["lab", lab, "worklist"] });
    },
  });
}
