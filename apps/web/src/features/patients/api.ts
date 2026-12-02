import { z } from "zod";

import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

import { patientSchema, type RegisterBody } from "./schemas";

const patients = z.array(patientSchema);

/** POST, never GET: a name or phone must never sit in a URL (decision 029). */
export const searchPatients = (lab: string, query: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/patients/search", patients, {
      method: "POST",
      accessToken: token,
      body: { query },
    }),
  );

export const recentPatients = (lab: string) =>
  withLabToken(lab, (token) => apiRequest("/patients/recent", patients, { accessToken: token }));

export const getPatient = (lab: string, id: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/patients/${id}`, patientSchema, { accessToken: token }),
  );

export type { RegisterBody };

export const registerPatient = (lab: string, body: RegisterBody, idempotencyKey: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/patients", patientSchema, {
      method: "POST",
      accessToken: token,
      headers: { "Idempotency-Key": idempotencyKey },
      body,
    }),
  );

export const findDuplicates = (lab: string, body: RegisterBody) =>
  withLabToken(lab, (token) =>
    apiRequest("/patients/duplicates", patients, {
      method: "POST",
      accessToken: token,
      body: {
        surname: body.surname,
        other_names: body.other_names,
        date_of_birth: body.date_of_birth,
        age_value: body.age_value,
        age_unit: body.age_unit,
        phone: body.phone,
      },
    }),
  );

export type PatientChanges = Partial<{
  surname: string;
  other_names: string;
  sex: "M" | "F";
  date_of_birth: string;
  phone: string | null;
  hospital_no: string | null;
  email: string | null;
  address: string | null;
}>;

export const updatePatient = (
  lab: string,
  id: string,
  changes: PatientChanges,
  idempotencyKey: string,
) =>
  withLabToken(lab, (token) =>
    apiRequest(`/patients/${id}`, patientSchema, {
      method: "PATCH",
      accessToken: token,
      headers: { "Idempotency-Key": idempotencyKey },
      body: changes,
    }),
  );
