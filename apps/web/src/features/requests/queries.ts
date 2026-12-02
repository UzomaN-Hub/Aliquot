"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  addDoctor,
  getLabels,
  allowPayLater,
  createRequest,
  getRequest,
  recordPayment,
  requestsForPatient,
  searchDoctors,
  type NewDoctor,
} from "./api";
import type { CreateRequestBody, LabRequest } from "./schemas";

export const requestKeys = {
  all: (lab: string) => ["lab", lab, "requests"] as const,
  one: (lab: string, id: string) => ["lab", lab, "requests", id] as const,
  forPatient: (lab: string, patientId: string) =>
    ["lab", lab, "requests", "patient", patientId] as const,
  doctors: (lab: string, query: string) => ["lab", lab, "doctors", query] as const,
  labels: (lab: string, id: string) => ["lab", lab, "requests", id, "labels"] as const,
};

export const newIdempotencyKey = () => crypto.randomUUID();

export function useDoctorSearch(lab: string, query: string) {
  return useQuery({
    queryKey: requestKeys.doctors(lab, query.trim()),
    queryFn: () => searchDoctors(lab, query.trim()),
    staleTime: 30_000,
    placeholderData: (previous) => previous,
  });
}

export function useAddDoctor(lab: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ doctor, key }: { doctor: NewDoctor; key: string }) =>
      addDoctor(lab, doctor, key),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["lab", lab, "doctors"] }),
  });
}

export function useRequest(lab: string, id: string) {
  return useQuery({
    queryKey: requestKeys.one(lab, id),
    queryFn: () => getRequest(lab, id),
    staleTime: 15_000,
  });
}

export function usePatientRequests(lab: string, patientId: string) {
  return useQuery({
    queryKey: requestKeys.forPatient(lab, patientId),
    queryFn: () => requestsForPatient(lab, patientId),
    staleTime: 15_000,
  });
}

export function useCreateRequest(lab: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ body, key }: { body: CreateRequestBody; key: string }) =>
      createRequest(lab, body, key),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: requestKeys.all(lab) }),
  });
}

/** Payment answers with the whole request: straight into the cache. */
function useRequestChange<V>(
  lab: string,
  id: string,
  run: (values: V, key: string) => Promise<LabRequest>,
) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ values, key }: { values: V; key: string }) => run(values, key),
    onSuccess: (request) => {
      queryClient.setQueryData(requestKeys.one(lab, id), request);
      return queryClient.invalidateQueries({ queryKey: requestKeys.all(lab) });
    },
  });
}

export const useRecordPayment = (lab: string, id: string) =>
  useRequestChange<{ method: "cash" | "transfer" | "pos"; amount_kobo: number }>(
    lab,
    id,
    (values, key) => recordPayment(lab, id, values, key),
  );

export const useAllowPayLater = (lab: string, id: string) =>
  useRequestChange<string>(lab, id, (reason, key) => allowPayLater(lab, id, reason, key));

export function useLabels(lab: string, id: string) {
  return useQuery({
    queryKey: requestKeys.labels(lab, id),
    queryFn: () => getLabels(lab, id),
    staleTime: 60_000,
    retry: false, // "not paid" is an answer, not a hiccup
  });
}
