"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { requestKeys } from "@/features/requests/queries";

import {
  collectSample,
  getVerificationQueue,
  getWorklist,
  receiveSample,
  rejectSample,
} from "./api";
import type { RejectionReason, Sample, Section } from "./schemas";

export const newIdempotencyKey = () => crypto.randomUUID();

export type ListMode = "bench" | "verification";

export const sampleKeys = {
  lists: (lab: string) => ["lab", lab, "worklist"] as const,
  worklist: (lab: string, section: Section, mode: ListMode = "bench") =>
    ["lab", lab, "worklist", mode, section] as const,
};

/**
 * A section's worklist. Always fresh (FRONTEND.md §4: worklists revalidate every time);
 * live updates refetch it at once, and without them it refreshes every 30 s.
 */
export function useWorklist(
  lab: string,
  section: Section,
  live: boolean,
  mode: ListMode = "bench",
) {
  return useQuery({
    queryKey: sampleKeys.worklist(lab, section, mode),
    queryFn: () =>
      mode === "bench" ? getWorklist(lab, section) : getVerificationQueue(lab, section),
    staleTime: 0,
    refetchInterval: live ? false : 30_000,
  });
}

/** Every sample change refreshes the request it belongs to (its containers list). */
function useSampleChange<V>(lab: string, run: (values: V) => Promise<Sample>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: (sample) =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: requestKeys.one(lab, sample.request.id) }),
        queryClient.invalidateQueries({ queryKey: ["lab", lab, "worklist"] }),
      ]),
  });
}

export const useCollectSample = (lab: string) =>
  useSampleChange<string>(lab, (id) => collectSample(lab, id, newIdempotencyKey()));

export const useReceiveSample = (lab: string) =>
  useSampleChange<string>(lab, (id) => receiveSample(lab, id, newIdempotencyKey()));

export const useRejectSample = (lab: string) =>
  useSampleChange<{ id: string; reason: RejectionReason; note?: string }>(
    lab,
    ({ id, reason, note }) => rejectSample(lab, id, { reason, note }, newIdempotencyKey()),
  );
