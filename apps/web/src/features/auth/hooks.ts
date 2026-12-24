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
      // The screen first (decision 070): forget the session here and in every tab at
      // once, so nothing stays readable while a sleeping server wakes. Then tell the
      // server; if that fails, its own idle limit ends the session anyway.
      announce(`lab:${lab}`, { type: "signed-out", reason });
      endSession(reason === "idle" ? "idle" : "user");
      try {
        await signOut(lab);
      } catch {
        // Network down: the session is already gone from this computer.
      }
    },
    [endSession, lab],
  );

  return { signOut: run, pending };
}
