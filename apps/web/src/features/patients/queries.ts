"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  getPatient,
  recentPatients,
  registerPatient,
  searchPatients,
  updatePatient,
  type PatientChanges,
  type RegisterBody,
} from "./api";

/** Query keys (FRONTEND.md §7). Search terms live only in this in-memory cache. */
export const patientKeys = {
  all: (lab: string) => ["lab", lab, "patients"] as const,
  recent: (lab: string) => ["lab", lab, "patients", "recent"] as const,
  search: (lab: string, query: string) => ["lab", lab, "patients", "search", query] as const,
  one: (lab: string, id: string) => ["lab", lab, "patients", id] as const,
};

export const newIdempotencyKey = () => crypto.randomUUID();

export function usePatientSearch(lab: string, query: string) {
  const searching = query.trim().length >= 2;
  return useQuery({
    queryKey: searching ? patientKeys.search(lab, query.trim()) : patientKeys.recent(lab),
    queryFn: () => (searching ? searchPatients(lab, query.trim()) : recentPatients(lab)),
    staleTime: 15_000,
    placeholderData: (previous) => previous, // keep the last results while typing
  });
}

export function usePatient(lab: string, id: string) {
  return useQuery({
    queryKey: patientKeys.one(lab, id),
    queryFn: () => getPatient(lab, id),
    staleTime: 30_000,
    enabled: id !== "", // e.g. a request page before its request has loaded
  });
}

export function useRegisterPatient(lab: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ body, key }: { body: RegisterBody; key: string }) =>
      registerPatient(lab, body, key),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: patientKeys.all(lab) }),
  });
}

export function useUpdatePatient(lab: string, id: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: ({ changes, key }: { changes: PatientChanges; key: string }) =>
      updatePatient(lab, id, changes, key),
    onSuccess: (patient) => {
      queryClient.setQueryData(patientKeys.one(lab, id), patient);
      return queryClient.invalidateQueries({ queryKey: patientKeys.all(lab) });
    },
  });
}
