import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import { sampleSchema, worklistSchema, type RejectionReason, type Section } from "./schemas";

const keyHeader = (key: string) => ({ "Idempotency-Key": key });

/** A barcode carries no patient data, so it may sit in the URL (decision 033). */
export const findSample = (lab: string, barcode: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/samples/barcode/${encodeURIComponent(barcode)}`, sampleSchema, {
      accessToken: token,
    }),
  );

export const collectSample = (lab: string, id: string, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/samples/${id}/collect`, sampleSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(key),
      body: {},
    }),
  );

export const receiveSample = (lab: string, id: string, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/samples/${id}/receive`, sampleSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(key),
    }),
  );

export const rejectSample = (
  lab: string,
  id: string,
  body: { reason: RejectionReason; note?: string },
  key: string,
) =>
  withLabToken(lab, (token) =>
    apiRequest(`/samples/${id}/reject`, sampleSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(key),
      body,
    }),
  );

export const getWorklist = (lab: string, section: Section) =>
  withLabToken(lab, (token) =>
    apiRequest(`/samples/worklist?section=${section}`, worklistSchema, { accessToken: token }),
  );

/** Decision 038: resulted samples waiting for a Chief Scientist. */
export const getVerificationQueue = (lab: string, section: Section) =>
  withLabToken(lab, (token) =>
    apiRequest(`/samples/verification?section=${section}`, worklistSchema, {
      accessToken: token,
    }),
  );
