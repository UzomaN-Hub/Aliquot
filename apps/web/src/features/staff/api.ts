import { z } from "zod";

import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import {
  sectionsSchema,
  staffMemberSchema,
  staffWithLinkSchema,
  type EditAccessValues,
  type InviteStaffValues,
} from "./schemas";

const keyHeader = (idempotencyKey: string) => ({ "Idempotency-Key": idempotencyKey });

export const listStaff = (lab: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/staff", z.array(staffMemberSchema), { accessToken: token }),
  );

export const getStaffMember = (lab: string, id: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/staff/${id}`, staffMemberSchema, { accessToken: token }),
  );

export const listAssignableSections = (lab: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/staff/sections", sectionsSchema, { accessToken: token }),
  );

export const inviteStaff = (lab: string, values: InviteStaffValues, idempotencyKey: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/staff", staffWithLinkSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(idempotencyKey),
      body: values,
    }),
  );

export const updateStaffMember = (
  lab: string,
  id: string,
  changes: Partial<EditAccessValues>,
  idempotencyKey: string,
) =>
  withLabToken(lab, (token) =>
    apiRequest(`/staff/${id}`, staffMemberSchema, {
      method: "PATCH",
      accessToken: token,
      headers: keyHeader(idempotencyKey),
      body: changes,
    }),
  );

export type StaffAction = "deactivate" | "reset-2fa";

export const changeStaffAccess = (
  lab: string,
  id: string,
  action: StaffAction,
  reason: string,
  idempotencyKey: string,
) =>
  withLabToken(lab, (token) =>
    apiRequest(`/staff/${id}/${action}`, staffMemberSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(idempotencyKey),
      body: { reason },
    }),
  );

export const reactivateStaff = (lab: string, id: string, reason: string, idempotencyKey: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/staff/${id}/reactivate`, staffWithLinkSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(idempotencyKey),
      body: { reason },
    }),
  );

export const newStaffInviteLink = (lab: string, id: string, idempotencyKey: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/staff/${id}/invite-link`, staffWithLinkSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(idempotencyKey),
    }),
  );
