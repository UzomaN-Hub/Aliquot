import type { z } from "zod";

import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import {
  antibioticSchema,
  listsLoadedSchema,
  microListsSchema,
  microSheetSchema,
  organismSchema,
  panelSchema,
  readySchema,
  type Gram,
  type MicroWork,
} from "./schemas";

/** Every write carries a fresh Idempotency-Key (CLAUDE.md). */
const send = <T>(
  lab: string,
  path: string,
  method: "POST" | "PATCH" | "PUT",
  schema: z.ZodType<T>,
  body?: unknown,
) =>
  withLabToken(lab, (token) =>
    apiRequest(path, schema, {
      method,
      accessToken: token,
      headers: { "Idempotency-Key": crypto.randomUUID() },
      body,
    }),
  );

export const getLists = (lab: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/micro/lists", microListsSchema, { accessToken: token }),
  );

export const loadDefaultLists = (lab: string) =>
  send(lab, "/micro/lists/defaults", "POST", listsLoadedSchema);

export const addOrganism = (lab: string, body: { name: string; gram: Gram }) =>
  send(lab, "/micro/organisms", "POST", organismSchema, body);

export const updateOrganism = (
  lab: string,
  id: string,
  body: Partial<{ name: string; gram: Gram; active: boolean }>,
) => send(lab, `/micro/organisms/${id}`, "PATCH", organismSchema, body);

export const addAntibiotic = (lab: string, body: { name: string; drug_class: string }) =>
  send(lab, "/micro/antibiotics", "POST", antibioticSchema, body);

export const updateAntibiotic = (
  lab: string,
  id: string,
  body: Partial<{ name: string; drug_class: string; active: boolean }>,
) => send(lab, `/micro/antibiotics/${id}`, "PATCH", antibioticSchema, body);

export const savePanel = (
  lab: string,
  id: string | null,
  body: { name: string; antibiotic_ids: string[]; active: boolean },
) =>
  id === null
    ? send(lab, "/micro/panels", "POST", panelSchema, body)
    : send(lab, `/micro/panels/${id}`, "PUT", panelSchema, body);

// ── The workbench (decision 057) ─────────────────────────────────────────
export const getSheet = (lab: string, sampleId: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/micro/samples/${sampleId}`, microSheetSchema, { accessToken: token }),
  );

export const saveWork = (
  lab: string,
  sampleId: string,
  testId: string,
  work: MicroWork,
  expectedVersion: number,
) =>
  send(lab, `/micro/samples/${sampleId}/tests/${testId}`, "PUT", microSheetSchema, {
    work,
    expected_version: expectedVersion,
  });

export const sendForVerification = (lab: string, sampleId: string) =>
  send(lab, `/micro/samples/${sampleId}/ready`, "POST", readySchema);

// ── Reports (decision 059): Chief Scientists only ───────────────────────
export const sendPreliminary = (lab: string, sampleId: string) =>
  send(lab, `/micro/samples/${sampleId}/preliminary`, "POST", microSheetSchema);

export const releaseFinal = (lab: string, sampleId: string) =>
  send(lab, `/micro/samples/${sampleId}/release`, "POST", microSheetSchema);

export const sendBack = (lab: string, sampleId: string, note: string) =>
  send(lab, `/micro/samples/${sampleId}/send-back`, "POST", microSheetSchema, { note });

export const amendWork = (
  lab: string,
  sampleId: string,
  testId: string,
  work: MicroWork,
  expectedVersion: number,
  reason: string,
) =>
  send(lab, `/micro/samples/${sampleId}/tests/${testId}/amend`, "PUT", microSheetSchema, {
    work,
    expected_version: expectedVersion,
    reason,
  });
