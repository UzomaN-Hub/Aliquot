import { z } from "zod";

import { ApiError, apiRequest } from "@/lib/api/client";
import type { Session } from "@/stores/session";

import {
  sessionResponseSchema,
  signInResponseSchema,
  verifiedSessionSchema,
  type SessionResponse,
  type SignInValues,
  type TwoStep,
} from "./schemas";

// Cookie routes need this header; a cross-site form can't send it (decision 013).
const CSRF = { "X-CSRF-Protection": "1" };

function toSession(response: SessionResponse): Session {
  return {
    accessToken: response.access_token,
    expiresAt: Date.now() + response.expires_in * 1000,
    user: {
      id: response.user.id,
      fullName: response.user.full_name,
      email: response.user.email,
      roles: response.user.roles,
      sections: response.user.sections,
    },
    lab: response.lab,
  };
}

/** Step 1. A session, or (Managers, Chief Scientists, anyone with 2FA on) the code step. */
export async function signIn(lab: string, values: SignInValues): Promise<Session | TwoStep> {
  const response = await apiRequest("/auth/sign-in", signInResponseSchema, {
    method: "POST",
    body: { lab, ...values },
  });
  return "step" in response ? response : toSession(response);
}

export type Verified = {
  session: Session;
  /** Only when this code turned two-step sign-in on: shown once. */
  recoveryCodes: string[] | null;
  /** Only after signing in with a recovery code. */
  recoveryCodesLeft: number | null;
};

/** Step 2: the 6-digit code (the first time, it also turns 2FA on). */
export async function verifyCode(lab: string, challenge: string, code: string): Promise<Verified> {
  const response = await apiRequest("/auth/verify", verifiedSessionSchema, {
    method: "POST",
    body: { lab, challenge, code },
  });
  return {
    session: toSession(response),
    recoveryCodes: response.recovery_codes ?? null,
    recoveryCodesLeft: null,
  };
}

/** Step 2 without the phone: a single-use recovery code. */
export async function verifyRecoveryCode(
  lab: string,
  challenge: string,
  recoveryCode: string,
): Promise<Verified> {
  const response = await apiRequest("/auth/recover", verifiedSessionSchema, {
    method: "POST",
    body: { lab, challenge, recovery_code: recoveryCode },
  });
  return {
    session: toSession(response),
    recoveryCodes: null,
    recoveryCodesLeft: response.recovery_codes_left ?? null,
  };
}

/**
 * New access token from the refresh cookie, or null when the session has ended.
 *
 * Runs under a Web Lock so only ONE tab refreshes at a time. Two tabs sending the
 * same refresh token would look like theft and end the session (ARCHITECTURE.md §9).
 * A tab that waited then sends the cookie the first tab just rotated.
 */
export async function refreshSession(lab: string): Promise<Session | null> {
  const run = async (): Promise<Session | null> => {
    try {
      const response = await apiRequest("/auth/refresh", sessionResponseSchema, {
        method: "POST",
        body: { lab },
        headers: CSRF,
      });
      return toSession(response);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) return null;
      throw error;
    }
  };
  if (typeof navigator !== "undefined" && navigator.locks) {
    return navigator.locks.request(`auth-refresh:${lab}`, run);
  }
  return run();
}

export async function signOut(lab: string): Promise<void> {
  await apiRequest("/auth/sign-out", null, { method: "POST", body: { lab }, headers: CSRF });
}

const linkSchema = z.object({
  purpose: z.enum(["invite", "reset"]),
  full_name: z.string(),
  email: z.string(),
  lab_name: z.string(),
});
export type LinkInfo = z.infer<typeof linkSchema>;

/** Who an invite/reset link is for. The token travels in the body, never a URL. */
export function checkLink(lab: string, token: string): Promise<LinkInfo> {
  return apiRequest("/auth/link", linkSchema, { method: "POST", body: { lab, token } });
}

export async function setPassword(lab: string, token: string, password: string): Promise<void> {
  await apiRequest("/auth/set-password", null, { method: "POST", body: { lab, token, password } });
}
