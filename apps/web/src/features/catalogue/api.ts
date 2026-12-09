import { z } from "zod";

import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import {
  defaultsLoadedSchema,
  specimenSchema,
  testDetailSchema,
  testSummarySchema,
  type AddTestBody,
  type NewParameterBody,
  type Range,
} from "./schemas";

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

export const listSpecimens = (lab: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/catalogue/specimens", z.array(specimenSchema), { accessToken: token }),
  );

export const addTest = (lab: string, body: AddTestBody, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/catalogue/tests", testDetailSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(key),
      body,
    }),
  );

export const addParameter = (lab: string, testId: string, body: NewParameterBody, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/catalogue/tests/${testId}/parameters`, testDetailSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(key),
      body,
    }),
  );

export const updateSpecimen = (
  lab: string,
  id: string,
  changes: { name?: string; container?: string },
  key: string,
) =>
  withLabToken(lab, (token) =>
    apiRequest(`/catalogue/specimens/${id}`, specimenSchema, {
      method: "PATCH",
      accessToken: token,
      headers: { "Idempotency-Key": key },
      body: changes,
    }),
  );
