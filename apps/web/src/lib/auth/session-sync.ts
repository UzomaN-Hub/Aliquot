/**
 * Keeping every tab of one lab (or the console) in step (ARCHITECTURE.md §9,
 * decision 030). BroadcastChannel where the browser has it, the `storage` event where
 * it doesn't. Only signals cross: never tokens or patient data.
 */
export type AuthMessage =
  { type: "signed-out"; reason: SignOutReason } | { type: "signed-in"; userId: string };

export type SignOutReason = "user" | "idle" | "ended";

const channelName = (scope: string) => `aliquot-auth:${scope}`;

/** This tab's own id: a tab hears its own broadcasts too, and must ignore them. */
const TAB_ID =
  typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : String(Math.random());

type Envelope = { from: string; message: AuthMessage };

export function openAuthChannel(scope: string, onMessage: (message: AuthMessage) => void) {
  const name = channelName(scope);
  if (typeof BroadcastChannel !== "undefined") {
    const channel = new BroadcastChannel(name);
    channel.onmessage = (event: MessageEvent<Envelope>) => {
      if (event.data.from !== TAB_ID) onMessage(event.data.message);
    };
    return {
      post: (message: AuthMessage) => channel.postMessage({ from: TAB_ID, message }),
      close: () => channel.close(),
    };
  }
  // Fallback: other tabs see a localStorage write as a `storage` event.
  const listener = (event: StorageEvent) => {
    if (event.key === name && event.newValue) {
      const envelope = JSON.parse(event.newValue) as Envelope;
      if (envelope.from !== TAB_ID) onMessage(envelope.message);
    }
  };
  window.addEventListener("storage", listener);
  return {
    post: (message: AuthMessage) => {
      window.localStorage.setItem(name, JSON.stringify({ from: TAB_ID, message, at: Date.now() }));
      window.localStorage.removeItem(name);
    },
    close: () => window.removeEventListener("storage", listener),
  };
}

/** Tell every other tab of this scope, from code that has no channel open. */
export function announce(scope: string, message: AuthMessage) {
  const channel = openAuthChannel(scope, () => {});
  channel.post(message);
  channel.close();
}

// ── Shared activity clock ────────────────────────────────────────────────
const activityKey = (scope: string) => `aliquot-activity:${scope}`;

/** When anyone last did something in any tab of this scope (epoch ms). */
export function lastActivity(scope: string): number {
  const stored = Number(window.localStorage.getItem(activityKey(scope)) ?? 0);
  return Number.isFinite(stored) ? stored : 0;
}

export function recordActivity(scope: string, at: number = Date.now()) {
  window.localStorage.setItem(activityKey(scope), String(at));
}
