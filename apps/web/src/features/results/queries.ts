"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { amendResults, getSheet, saveResults, sendBack, verifyResults } from "./api";
import type { AmendBody, SaveBody, Sheet } from "./schemas";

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
    onSuccess: async (sheet) => {
      queryClient.setQueryData(resultKeys.sheet(lab, sampleId), sheet);
      await queryClient.invalidateQueries({ queryKey: ["lab", lab, "alerts"] });
      return queryClient.invalidateQueries({ queryKey: ["lab", lab, "worklist"] });
    },
  });
}

/** Verify and release, or send back: both answer with the sheet as it now stands. */
function useSheetAction<V>(lab: string, sampleId: string, run: (values: V) => Promise<Sheet>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: async (sheet) => {
      queryClient.setQueryData(resultKeys.sheet(lab, sampleId), sheet);
      // A release or amendment starts a new report (decision 041).
      await queryClient.invalidateQueries({ queryKey: ["lab", lab, "reports", sampleId] });
      // Saving can open or withdraw a critical alert (decision 045): refresh the banner.
      await queryClient.invalidateQueries({ queryKey: ["lab", lab, "alerts"] });
      return queryClient.invalidateQueries({ queryKey: ["lab", lab, "worklist"] });
    },
  });
}

export const useVerify = (lab: string, sampleId: string) =>
  useSheetAction<void>(lab, sampleId, () => verifyResults(lab, sampleId, crypto.randomUUID()));

export const useSendBack = (lab: string, sampleId: string) =>
  useSheetAction<string>(lab, sampleId, (comment) =>
    sendBack(lab, sampleId, comment, crypto.randomUUID()),
  );

/** Decision 039: corrected values after release, with the reason. */
export const useAmend = (lab: string, sampleId: string) =>
  useSheetAction<AmendBody>(lab, sampleId, (body) =>
    amendResults(lab, sampleId, body, crypto.randomUUID()),
  );
