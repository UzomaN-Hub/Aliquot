import { withLabToken } from "@/features/auth/api";
import { ApiError, apiRequest, NETWORK_ERROR } from "@/lib/api/client";

import { linkOpenedSchema, linkStateSchema, patientLinkSchema } from "./schemas";

// Public calls (no sign-in). The token travels in the body, never in a URL.
export const checkLink = (token: string) =>
  apiRequest("/public/result-links/check", linkStateSchema, { method: "POST", body: { token } });

export const openLink = (token: string, digits: string) =>
  apiRequest("/public/result-links/open", linkOpenedSchema, {
    method: "POST",
    body: { token, digits },
  });

/** The patient's PDF, saved to their device (it's their own result). */
export async function downloadPdf(grant: string): Promise<void> {
  let response: Response;
  try {
    response = await fetch("/api/v1/public/result-links/pdf", {
      method: "POST",
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ grant }),
    });
  } catch {
    throw new ApiError(0, NETWORK_ERROR, "Can't reach the server. Check your connection.");
  }
  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as {
      code?: string;
      message?: string;
    } | null;
    throw new ApiError(
      response.status,
      body?.code ?? "unexpected_response",
      body?.message ?? "Something went wrong. Try again.",
    );
  }
  const name = /filename="([^"]+)"/.exec(response.headers.get("content-disposition") ?? "")?.[1];
  const url = URL.createObjectURL(await response.blob());
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = name ?? "result.pdf";
  anchor.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

// Staff: make the link (Front Desk, Manager).
export const createPatientLink = (lab: string, sampleId: string, key: string) =>
  withLabToken(lab, (token) =>
    apiRequest(`/reports/sample/${sampleId}/patient-link`, patientLinkSchema, {
      method: "POST",
      accessToken: token,
      headers: { "Idempotency-Key": key },
    }),
  );
