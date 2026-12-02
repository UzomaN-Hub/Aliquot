"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";

import { requestKeys } from "@/features/requests/queries";

import { collectSample, receiveSample, rejectSample } from "./api";
import type { RejectionReason, Sample } from "./schemas";

export const newIdempotencyKey = () => crypto.randomUUID();

/** Every sample change refreshes the request it belongs to (its containers list). */
function useSampleChange<V>(lab: string, run: (values: V) => Promise<Sample>) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: run,
    onSuccess: (sample) =>
      queryClient.invalidateQueries({ queryKey: requestKeys.one(lab, sample.request.id) }),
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
