import { z } from "zod";

import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import { doctorSchema, labelsSchema, requestSchema, type CreateRequestBody } from "./schemas";

const keyHeader = (key: string) => ({ "Idempotency-Key": key });

export const searchDoctors = (lab: string, query: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/doctors/search", z.array(doctorSchema), {
      method: "POST",
      accessToken: token,
      body: { query },
    }),
  );

export type NewDoctor = {
  name: string;
  phone?: string;
  facility?: string;
};

export const addDoctor = (lab: string, doctor: NewDoctor, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/doctors", doctorSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(key),
      body: doctor,
    }),
  );

export const createRequest = (lab: string, body: CreateRequestBody, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/requests", requestSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(key),
      body,
    }),
  );

export const getRequest = (lab: string, id: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/requests/${id}`, requestSchema, { accessToken: token }),
  );

export const requestsForPatient = (lab: string, patientId: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/requests/for-patient/${patientId}`, z.array(requestSchema), {
      accessToken: token,
    }),
  );

export const recordPayment = (
  lab: string,
  id: string,
  payment: { method: "cash" | "transfer" | "pos"; amount_kobo: number },
  key: string,
) =>
  withLabToken(lab, (token) =>
    apiRequest(`/requests/${id}/payment`, requestSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(key),
      body: payment,
    }),
  );

export const allowPayLater = (lab: string, id: string, reason: string, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/requests/${id}/pay-later`, requestSchema, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(key),
      body: { reason },
    }),
  );

export const getLabels = (lab: string, id: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/requests/${id}/labels`, labelsSchema, { accessToken: token }),
  );

export const markLabelsPrinted = (lab: string, id: string, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/requests/${id}/labels/printed`, null, {
      method: "POST",
      accessToken: token,
      headers: keyHeader(key),
    }),
  );
