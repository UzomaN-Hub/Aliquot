"use client";

import { useCallback, useState } from "react";

import { announce, type SignOutReason } from "@/lib/auth/session-sync";
import { useSessionStore } from "@/stores/session";

import { signOut } from "./api";

/** Sign out of this device. Even if the server can't be reached, this tab forgets the
 *  session; the refresh token then expires on its own. Every other tab of this lab is
 *  told at once and goes to sign-in too (decision 030). The SessionGate does the one
 *  redirect, with the reason: two redirects raced before. */
export function useSignOut(lab: string) {
  const endSession = useSessionStore((state) => state.endSession);
  const [pending, setPending] = useState(false);

  const run = useCallback(
    async (reason: SignOutReason = "user") => {
      setPending(true);
      try {
        await signOut(lab);
      } catch {
        // Network down: still forget the session locally (below).
      } finally {
        announce(`lab:${lab}`, { type: "signed-out", reason });
        endSession(reason === "idle" ? "idle" : "user");
      }
    },
    [endSession, lab],
  );

  return { signOut: run, pending };
}
