import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import { sheetSchema, type SaveBody } from "./schemas";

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
