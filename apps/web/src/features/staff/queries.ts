"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import {
  changeStaffAccess,
  getStaffMember,
  inviteStaff,
  listAssignableSections,
  listStaff,
  newStaffInviteLink,
  reactivateStaff,
  updateStaffMember,
  type StaffAction,
} from "./api";
import type { EditAccessValues, InviteStaffValues } from "./schemas";

/** Query keys in one place (FRONTEND.md §7). Lab first: two labs never share a cache. */
export const staffKeys = {
  all: (lab: string) => ["lab", lab, "staff"] as const,
  member: (lab: string, id: string) => ["lab", lab, "staff", id] as const,
  sections: (lab: string) => ["lab", lab, "sections"] as const,
};

/** A fresh key per submit; a retry of the same submit reuses it (decision 027). */
export const newIdempotencyKey = () => crypto.randomUUID();

export function useStaff(lab: string) {
  return useQuery({
    queryKey: staffKeys.all(lab),
    queryFn: () => listStaff(lab),
    staleTime: 30_000,
  });
}

export function useStaffMember(lab: string, id: string) {
  return useQuery({
    queryKey: staffKeys.member(lab, id),
    queryFn: () => getStaffMember(lab, id),
    staleTime: 30_000,
  });
}

export function useAssignableSections(lab: string) {
  return useQuery({
    queryKey: staffKeys.sections(lab),
    queryFn: () => listAssignableSections(lab),
    staleTime: 5 * 60_000,
  });
}

/** After any change, the list and the profile (both under `all`) load again. */
function useRefreshStaff(lab: string) {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: staffKeys.all(lab) });
}

export function useInviteStaff(lab: string) {
  const refresh = useRefreshStaff(lab);
  return useMutation({
    mutationFn: ({ values, key }: { values: InviteStaffValues; key: string }) =>
      inviteStaff(lab, values, key),
    onSuccess: refresh,
  });
}

export function useUpdateStaffMember(lab: string, id: string) {
  const refresh = useRefreshStaff(lab);
  return useMutation({
    mutationFn: ({ changes, key }: { changes: Partial<EditAccessValues>; key: string }) =>
      updateStaffMember(lab, id, changes, key),
    onSuccess: refresh,
  });
}

export function useChangeStaffAccess(lab: string, id: string) {
  const refresh = useRefreshStaff(lab);
  return useMutation({
    mutationFn: ({ action, reason, key }: { action: StaffAction; reason: string; key: string }) =>
      changeStaffAccess(lab, id, action, reason, key),
    onSuccess: refresh,
  });
}

export function useReactivateStaff(lab: string, id: string) {
  const refresh = useRefreshStaff(lab);
  return useMutation({
    mutationFn: ({ reason, key }: { reason: string; key: string }) =>
      reactivateStaff(lab, id, reason, key),
    onSuccess: refresh,
  });
}

export function useNewStaffInviteLink(lab: string, id: string) {
  const refresh = useRefreshStaff(lab);
  return useMutation({
    mutationFn: ({ key }: { key: string }) => newStaffInviteLink(lab, id, key),
    onSuccess: refresh,
  });
}
