"use client";

import { useEffect, useRef, useState } from "react";

import { lastActivity, recordActivity } from "./session-sync";

export const IDLE_LIMIT_MS = 5 * 60_000; // decision 070 (was 15, decision 030)
export const IDLE_LIMIT_MINUTES = IDLE_LIMIT_MS / 60_000;
export const IDLE_WARNING_MS = 60_000;
const RECORD_EVERY_MS = 5_000;
// Well inside the server's own 5-minute limit while someone is working.
const KEEP_ALIVE_EVERY_MS = 2 * 60_000;
const ACTIVITY_EVENTS = ["pointerdown", "keydown", "wheel", "touchstart", "mousemove"] as const;

/**
 * Signs out after 5 minutes with no activity in ANY tab of this scope (one lab, or
 * the console), with a one-minute warning. While someone is active, `keepAlive`
 * pings the server every couple of minutes, so typing a long form without saving
 * never looks idle to the server either.
 *
 * The time is checked BEFORE any activity counts (decision 070). A background tab or
 * a sleeping laptop slows or stops the 1-second clock; without this, the first mouse
 * movement on return would reset the clock and leave yesterday's screen readable.
 * So on return (tab shown, window focused, page restored) and on every movement, a
 * quiet spell past the limit signs out first, and the movement doesn't count.
 */
export function useIdleTimeout({
  scope,
  onIdle,
  keepAlive,
  limitMs = IDLE_LIMIT_MS,
  warningMs = IDLE_WARNING_MS,
}: {
  scope: string;
  onIdle: () => void;
  keepAlive: () => Promise<unknown>;
  limitMs?: number;
  warningMs?: number;
}) {
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);
  const handlers = useRef({ onIdle, keepAlive });
  useEffect(() => {
    handlers.current = { onIdle, keepAlive };
  });

  useEffect(() => {
    let lastRecorded = 0;
    let lastPing = Date.now();
    let done = false;
    recordActivity(scope);

    const expire = () => {
      if (done) return;
      done = true;
      setSecondsLeft(null);
      handlers.current.onIdle();
    };
    const pastLimit = () => Date.now() - lastActivity(scope) >= limitMs;

    const onActivity = () => {
      if (done) return;
      if (pastLimit()) {
        expire(); // came back too late: this movement doesn't count
        return;
      }
      const now = Date.now();
      if (now - lastRecorded < RECORD_EVERY_MS) return;
      lastRecorded = now;
      recordActivity(scope, now);
      if (now - lastPing > KEEP_ALIVE_EVERY_MS) {
        lastPing = now;
        void handlers.current.keepAlive().catch(() => {});
      }
    };

    const tick = () => {
      if (done) return;
      const quiet = Date.now() - lastActivity(scope);
      if (quiet >= limitMs) {
        expire();
      } else if (quiet >= limitMs - warningMs) {
        setSecondsLeft(Math.ceil((limitMs - quiet) / 1000));
      } else {
        setSecondsLeft(null);
      }
    };

    // Returning to the tab: check the clock at once, before anything else happens.
    const onReturn = () => {
      if (document.visibilityState === "visible") tick();
    };

    for (const name of ACTIVITY_EVENTS)
      window.addEventListener(name, onActivity, { passive: true });
    document.addEventListener("visibilitychange", onReturn);
    window.addEventListener("focus", onReturn);
    window.addEventListener("pageshow", onReturn);
    const timer = window.setInterval(tick, 1000);
    return () => {
      done = true;
      for (const name of ACTIVITY_EVENTS) window.removeEventListener(name, onActivity);
      document.removeEventListener("visibilitychange", onReturn);
      window.removeEventListener("focus", onReturn);
      window.removeEventListener("pageshow", onReturn);
      window.clearInterval(timer);
    };
  }, [scope, limitMs, warningMs]);

  /** "Stay signed in": counts as activity everywhere and tells the server now. */
  function stay() {
    recordActivity(scope);
    setSecondsLeft(null);
    void handlers.current.keepAlive().catch(() => {});
  }

  return { secondsLeft, stay };
}
