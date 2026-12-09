import { withLabToken } from "@/features/auth/api";
import { ApiError, apiRequest, NETWORK_ERROR } from "@/lib/api/client";

import { labSettingsSchema, type LabSettings, type Signatory } from "./schemas";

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
  withLabToken(lab, (token) => sendLogo("PUT", token, key, file));

export const removeLogo = (lab: string, key: string) =>
  withLabToken(lab, (token) => sendLogo("DELETE", token, key));

async function sendLogo(
  method: "PUT" | "DELETE",
  token: string,
  key: string,
  file?: File,
): Promise<LabSettings> {
  let body: FormData | undefined;
  if (file) {
    body = new FormData();
    body.append("logo", file);
  }
  let response: Response;
  try {
    response = await fetch("/api/v1/lab/logo", {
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
  return labSettingsSchema.parse(json);
}
