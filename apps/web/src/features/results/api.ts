import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import { sheetSchema, type AmendBody, type SaveBody } from "./schemas";

export const getSheet = (lab: string, sampleId: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/results/sample/${sampleId}`, sheetSchema, { accessToken: token }),
  );

export const saveResults = (lab: string, sampleId: string, body: SaveBody, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/results/sample/${sampleId}`, sheetSchema, {
      method: "PUT",
      accessToken: token,
      headers: { "Idempotency-Key": key },
      body,
    }),
  );

export const verifyResults = (lab: string, sampleId: string, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/results/sample/${sampleId}/verify`, sheetSchema, {
      method: "POST",
      accessToken: token,
      headers: { "Idempotency-Key": key },
    }),
  );

export const sendBack = (lab: string, sampleId: string, comment: string, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/results/sample/${sampleId}/send-back`, sheetSchema, {
      method: "POST",
      accessToken: token,
      headers: { "Idempotency-Key": key },
      body: { comment },
    }),
  );

export const amendResults = (lab: string, sampleId: string, body: AmendBody, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/results/sample/${sampleId}/amend`, sheetSchema, {
      method: "POST",
      accessToken: token,
      headers: { "Idempotency-Key": key },
      body,
    }),
  );
