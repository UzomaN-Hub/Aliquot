/**
 * Closing every tab signs you out (decision 051).
 *
 * The refresh cookie is a browser-session cookie, so it lives until the whole BROWSER
 * closes. On a shared lab computer people close the tab, not the browser, and the
 * next person could reopen the lab from History still signed in. So a page that
 * loads with no session in memory first asks: is this lab still open somewhere?
 *
 * - This same tab reloading (or moving to another lab page by a full load) is fine:
 *   on the way out it stamped the time in sessionStorage, which belongs to the tab.
 * - Another tab of this lab still open and signed in answers over a
 *   BroadcastChannel within a moment.
 * - Otherwise every tab was closed: the caller ends the session on the server too,
 *   so the cookie left in the browser is worth nothing, even from the dev tools.
 *
 * Only a signal crosses the channel, never a token or patient data.
 */

/** A reload takes a second or two; a tab closed and reopened later is past this. */
const RELOAD_GRACE_MS = 10_000;
/** How long to wait for another open tab to answer. */
const ANSWER_WAIT_MS = 400;

type PresenceMessage = { type: "anyone-open" } | { type: "open" };

const stampKey = (scope: string) => `aliquot-tab-left:${scope}`;
const channelName = (scope: string) => `aliquot-presence:${scope}`;

/**
 * Run by a signed-in shell for as long as it is on screen: answers new tabs asking
 * whether the lab is open, and stamps this tab as it leaves (reload, close, or a full
 * page load elsewhere). Returns the clean-up.
 */
export function keepPresence(scope: string): () => void {
  const stamp = () => window.sessionStorage.setItem(stampKey(scope), String(Date.now()));
  window.addEventListener("pagehide", stamp);
  if (typeof BroadcastChannel === "undefined") {
    return () => window.removeEventListener("pagehide", stamp);
  }
  const channel = new BroadcastChannel(channelName(scope));
  channel.onmessage = (event: MessageEvent<PresenceMessage>) => {
    if (event.data.type === "anyone-open") channel.postMessage({ type: "open" });
  };
  return () => {
    window.removeEventListener("pagehide", stamp);
    channel.close();
  };
}

/** True when this tab is reloading or another tab of the scope is open and signed in. */
export async function stillOpen(scope: string): Promise<boolean> {
  // Read, not removed: the page may ask twice while it starts, and both must agree.
  // It goes stale on its own after a few seconds.
  const left = Number(window.sessionStorage.getItem(stampKey(scope)) ?? 0);
  if (Number.isFinite(left) && Date.now() - left < RELOAD_GRACE_MS) return true;
  if (typeof BroadcastChannel === "undefined") return true; // very old browser: keep today's rules

  return new Promise((resolve) => {
    const channel = new BroadcastChannel(channelName(scope));
    const finish = (open: boolean) => {
      window.clearTimeout(timer);
      channel.close();
      resolve(open);
    };
    const timer = window.setTimeout(() => finish(false), ANSWER_WAIT_MS);
    channel.onmessage = (event: MessageEvent<PresenceMessage>) => {
      if (event.data.type === "open") finish(true);
    };
    channel.postMessage({ type: "anyone-open" });
  });
}
