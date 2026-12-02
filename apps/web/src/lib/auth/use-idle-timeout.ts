"use client";

import { useEffect, useRef, useState } from "react";

import { lastActivity, recordActivity } from "./session-sync";

export const IDLE_LIMIT_MS = 15 * 60_000; // decision 030: shared lab computers
export const IDLE_WARNING_MS = 60_000;
const RECORD_EVERY_MS = 5_000;
const KEEP_ALIVE_EVERY_MS = 4 * 60_000;
const ACTIVITY_EVENTS = ["pointerdown", "keydown", "wheel", "touchstart", "mousemove"] as const;

/**
 * Signs out after 15 minutes with no activity in ANY tab of this scope (one lab, or
 * the console), with a one-minute warning. While someone is active, `keepAlive`
 * pings the server every few minutes, so typing a long form without saving never
 * looks idle to the server either.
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

    const onActivity = () => {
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
        done = true;
        setSecondsLeft(null);
        handlers.current.onIdle();
      } else if (quiet >= limitMs - warningMs) {
        setSecondsLeft(Math.ceil((limitMs - quiet) / 1000));
      } else {
        setSecondsLeft(null);
      }
    };

    for (const name of ACTIVITY_EVENTS)
      window.addEventListener(name, onActivity, { passive: true });
    const timer = window.setInterval(tick, 1000);
    return () => {
      done = true;
      for (const name of ACTIVITY_EVENTS) window.removeEventListener(name, onActivity);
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
