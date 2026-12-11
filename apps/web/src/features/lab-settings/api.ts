import { withLabToken } from "@/features/auth/api";
import { ApiError, apiRequest, NETWORK_ERROR } from "@/lib/api/client";

import type { z } from "zod";

import {
  labSettingsSchema,
  landingSchema,
  type Landing,
  type LandingForm,
  type Signatory,
} from "./schemas";

export type SettingsPatch = Partial<{
  legal_name: string;
  address: string;
  phone: string;
  email: string;
  signatories: Signatory[];
  link_expiry_hours: number;
  escalation_minutes: number;
}>;

export const getSettings = (lab: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/lab/settings", labSettingsSchema, { accessToken: token }),
  );

export const updateSettings = (lab: string, body: SettingsPatch, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/lab/settings", labSettingsSchema, {
      method: "PATCH",
      accessToken: token,
      headers: { "Idempotency-Key": key },
      body,
    }),
  );

/** The logo goes as a file upload (multipart), not JSON. */
export const uploadLogo = (lab: string, file: File, key: string) =>
  withLabToken(lab, (token) =>
    sendFile("/lab/logo", "logo", labSettingsSchema, "PUT", token, key, file),
  );

export const removeLogo = (lab: string, key: string) =>
  withLabToken(lab, (token) =>
    sendFile("/lab/logo", "logo", labSettingsSchema, "DELETE", token, key),
  );

// ── The landing page (decision 055) ──────────────────────────────────────
export const getLanding = (lab: string) =>
  withLabToken(lab, (token) => apiRequest("/lab/landing", landingSchema, { accessToken: token }));

export const updateLanding = (lab: string, body: LandingForm, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/lab/landing", landingSchema, {
      method: "PUT",
      accessToken: token,
      headers: { "Idempotency-Key": key },
      body,
    }),
  );

export const uploadBackground = (lab: string, file: File, key: string): Promise<Landing> =>
  withLabToken(lab, (token) =>
    sendFile("/lab/landing/background", "background", landingSchema, "PUT", token, key, file),
  );

export const removeBackground = (lab: string, key: string): Promise<Landing> =>
  withLabToken(lab, (token) =>
    sendFile("/lab/landing/background", "background", landingSchema, "DELETE", token, key),
  );

/** A picture goes as a file upload (multipart), not JSON. */
async function sendFile<T>(
  path: string,
  field: string,
  schema: z.ZodType<T>,
  method: "PUT" | "DELETE",
  token: string,
  key: string,
  file?: File,
): Promise<T> {
  let body: FormData | undefined;
  if (file) {
    body = new FormData();
    body.append(field, file);
  }
  let response: Response;
  try {
    response = await fetch(`/api/v1${path}`, {
      method,
      credentials: "same-origin",
      cache: "no-store",
      headers: { Authorization: `Bearer ${token}`, "Idempotency-Key": key },
      body,
    });
  } catch {
    throw new ApiError(0, NETWORK_ERROR, "Can't reach the server. Check your connection.");
  }
  const json: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const error = json as { code?: string; message?: string; field?: string } | null;
    throw new ApiError(
      response.status,
      error?.code ?? "unexpected_response",
      error?.message ?? "Something went wrong. Try again.",
      error?.field,
    );
  }
  return schema.parse(json);
}
