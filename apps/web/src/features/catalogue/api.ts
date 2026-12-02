import { z } from "zod";

import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import { defaultsLoadedSchema, testDetailSchema, testSummarySchema, type Range } from "./schemas";

const keyHeader = (idempotencyKey: string) => ({ "Idempotency-Key": idempotencyKey });

export const listTests = (lab: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/catalogue/tests", z.array(testSummarySchema), { accessToken: token }),
  );

export const getTest = (lab: string, id: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/catalogue/tests/${id}`, testDetailSchema, { accessToken: token }),
  );

export const loadDefaults = (lab: string, idempotencyKey: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/catalogue/defaults", defaultsLoadedSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(idempotencyKey),
    }),
  );

export type TestChanges = {
  name?: string;
  price_kobo?: number | null;
  tat_minutes?: number;
  active?: boolean;
};

export const updateTest = (lab: string, id: string, changes: TestChanges, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/catalogue/tests/${id}`, testDetailSchema, {
      method: "PATCH",
      accessToken: token,
      headers: keyHeader(key),
      body: changes,
    }),
  );

export type ParameterChanges = { name?: string; unit?: string | null; decimals?: number };

export const updateParameter = (
  lab: string,
  parameterId: string,
  changes: ParameterChanges,
  key: string,
) =>
  withLabToken(lab, (token) =>
    apiRequest(`/catalogue/parameters/${parameterId}`, testDetailSchema, {
      method: "PATCH",
      accessToken: token,
      headers: keyHeader(key),
      body: changes,
    }),
  );

export const replaceRanges = (lab: string, parameterId: string, ranges: Range[], key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/catalogue/parameters/${parameterId}/ranges`, testDetailSchema, {
      method: "PUT",
      accessToken: token,
      headers: keyHeader(key),
      body: { ranges },
    }),
  );
