import { create } from "zustand";

import type { Role, Section } from "@/features/auth/schemas";

/**
 * The signed-in session, in memory only (FRONTEND.md §6, §13). Never persisted:
 * a reload asks the API for a fresh token through the httpOnly refresh cookie.
 */
export type Session = {
  accessToken: string;
  /** Epoch ms when the access token expires. */
  expiresAt: number;
  user: { id: string; fullName: string; email: string; roles: Role[]; sections: Section[] };
  lab: { name: string; slug: string; timezone: string };
};

/** Why the session ended, when it did: the SessionGate turns this into ONE redirect
 *  to sign-in with the reason (decision 030). Two places redirecting raced before. */
export type EndedReason = "user" | "idle" | "elsewhere" | "ended";

type SessionState = {
  session: Session | null;
  ended: EndedReason | null;
  setSession: (session: Session) => void;
  clearSession: () => void;
  endSession: (reason: EndedReason) => void;
};

export const useSessionStore = create<SessionState>()((set) => ({
  session: null,
  ended: null,
  setSession: (session) => set({ session, ended: null }),
  clearSession: () => set({ session: null }),
  endSession: (reason) => set({ session: null, ended: reason }),
}));
