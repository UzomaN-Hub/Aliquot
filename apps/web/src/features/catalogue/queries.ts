"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  addParameter,
  addTest,
  getTest,
  listSpecimens,
  listTests,
  loadDefaults,
  replaceRanges,
  type ParameterChanges,
  type TestChanges,
  updateParameter,
  updateSpecimen,
  updateTest,
} from "./api";
import type { AddTestBody, NewParameterBody } from "./schemas";
import type { Range, TestDetail } from "./schemas";

/** Query keys in one place (FRONTEND.md §7). Lab first: two labs never share a cache. */
export const catalogueKeys = {
  all: (lab: string) => ["lab", lab, "catalogue"] as const,
  test: (lab: string, id: string) => ["lab", lab, "catalogue", id] as const,
  specimens: (lab: string) => ["lab", lab, "catalogue", "specimens"] as const,
};

/** A fresh key per submit; a retry of the same submit reuses it (decision 027). */
export const newIdempotencyKey = () => crypto.randomUUID();

export function useTests(lab: string) {
  return useQuery({
    queryKey: catalogueKeys.all(lab),
    queryFn: () => listTests(lab),
    staleTime: 60_000,
  });
}

export function useTest(lab: string, id: string) {
  return useQuery({
    queryKey: catalogueKeys.test(lab, id),
    queryFn: () => getTest(lab, id),
    staleTime: 60_000,
  });
}

export function useLoadDefaults(lab: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ key }: { key: string }) => loadDefaults(lab, key),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: catalogueKeys.all(lab) }),
  });
}

/** Every edit answers with the whole test: put it straight into the cache, then let
 *  the list refresh (prices and on/off show there too). */
function useTestEdit<V>(
  lab: string,
  id: string,
  run: (values: V, key: string) => Promise<TestDetail>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ values, key }: { values: V; key: string }) => run(values, key),
    onSuccess: (detail) => {
      queryClient.setQueryData(catalogueKeys.test(lab, id), detail);
      return queryClient.invalidateQueries({ queryKey: catalogueKeys.all(lab), exact: true });
    },
  });
}

export const useUpdateTest = (lab: string, id: string) =>
  useTestEdit<TestChanges>(lab, id, (values, key) => updateTest(lab, id, values, key));

export const useUpdateParameter = (lab: string, testId: string, parameterId: string) =>
  useTestEdit<ParameterChanges>(lab, testId, (values, key) =>
    updateParameter(lab, parameterId, values, key),
  );

export const useReplaceRanges = (lab: string, testId: string, parameterId: string) =>
  useTestEdit<Range[]>(lab, testId, (values, key) => replaceRanges(lab, parameterId, values, key));

export function useSpecimens(lab: string) {
  return useQuery({
    queryKey: catalogueKeys.specimens(lab),
    queryFn: () => listSpecimens(lab),
    staleTime: 60_000,
  });
}

export function useAddTest(lab: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ body, key }: { body: AddTestBody; key: string }) => addTest(lab, body, key),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: catalogueKeys.all(lab) }),
  });
}

export const useAddParameter = (lab: string, testId: string) =>
  useTestEdit<NewParameterBody>(lab, testId, (values, key) =>
    addParameter(lab, testId, values, key),
  );

/** Decision 048: the lab names its specimens and containers as its tubes are labelled. */
export function useUpdateSpecimen(lab: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ id, ...changes }: { id: string; name: string; container: string }) =>
      updateSpecimen(lab, id, changes, newIdempotencyKey()),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: catalogueKeys.all(lab) }),
  });
}
