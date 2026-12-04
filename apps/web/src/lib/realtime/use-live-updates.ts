"use client";

import { useEffect, useRef, useState } from "react";
import { z } from "zod";

import { withLabToken } from "@/features/auth/api";
import { apiRequest } from "@/lib/api/client";

/**
 * Live updates (ARCHITECTURE.md "Live updates", FRONTEND.md §5, decision 036).
 *
 * 1. Ask the API for a ticket through the normal, signed-in proxy.
 * 2. Open an EventSource straight to the API with it (long streams never ride the proxy).
 * 3. On each "change", call `onChange`; the page refetches through the normal API, so
 *    the stream itself never carries patient details.
 * If live updates are off or the connection drops, the page falls back to refreshing
 * every 30 s and tries to reconnect in the background, waiting a little longer each time.
 */
export type LiveStatus = "connecting" | "live" | "polling";
export type LiveChange = { type: string; section: string; sample_id?: string };

const ticketSchema = z.object({ stream_url: z.url(), expires_in: z.number() });
const RETRY_SECONDS = [5, 15, 30, 60];

const getTicket = (lab: string) =>
  withLabToken(lab, (token) =>
    apiRequest("/realtime/ticket", ticketSchema, { method: "POST", accessToken: token }),
  );

export function useLiveUpdates(lab: string, onChange: (change: LiveChange) => void): LiveStatus {
  const [status, setStatus] = useState<LiveStatus>("connecting");
  const handler = useRef(onChange);
  useEffect(() => {
    handler.current = onChange;
  });

  useEffect(() => {
    if (!lab) return;
    let source: EventSource | null = null;
    let retry: ReturnType<typeof setTimeout> | null = null;
    let attempt = 0;
    let stopped = false;

    const later = () => {
      if (stopped) return;
      setStatus("polling");
      const wait = RETRY_SECONDS[Math.min(attempt, RETRY_SECONDS.length - 1)] ?? 60;
      attempt += 1;
      retry = setTimeout(() => void connect(), wait * 1000);
    };

    const connect = async () => {
      let url: string;
      try {
        url = (await getTicket(lab)).stream_url;
      } catch {
        later(); // live updates off, or offline: keep refreshing, try again soon
        return;
      }
      if (stopped) return;
      source = new EventSource(url);
      source.addEventListener("ready", () => {
        attempt = 0;
        setStatus("live");
      });
      source.addEventListener("change", (event) => {
        try {
          handler.current(JSON.parse((event as MessageEvent<string>).data) as LiveChange);
        } catch {
          // A malformed note is ignored; the 30 s refresh still catches up.
        }
      });
      const reconnect = () => {
        source?.close();
        source = null;
        later();
      };
      source.addEventListener("ended", reconnect);
      source.onerror = reconnect; // dropped, or the half-hour limit: a fresh ticket
    };

    void connect();
    return () => {
      stopped = true;
      source?.close();
      if (retry) clearTimeout(retry);
    };
  }, [lab]);

  return status;
}
