# 036 — The live section worklist, and camera scanning

**Date:** 2026-12-04 · **Status:** Accepted

## Context
Stage 6's gate: "Sample appears live on the worklist." ARCHITECTURE.md already chose Server-Sent Events (SSE) fed by Redis pub/sub, per lab and section, with a 30 s polling fallback. FRONTEND.md §5 chose a single-use ticket, so the stream goes straight to the API and never through the web proxy. STACK.md lists @zxing/browser for camera scanning. This record covers how we built them.

## Decision
- **Worklist** (`GET /v1/samples/worklist?section=`):
  - shows the section's samples that are `received` or `in_progress`, **STAT first, then the earliest due**, up to 300 (the most urgent);
  - is open only to that section's Lab and Chief Scientists.
- **STAT copied onto each sample** (`samples.is_stat`, migration 0014), like prices and specimens. The worklist then sorts within one table, and a partial index holds exactly those samples in exactly that order. `EXPLAIN ANALYZE` shows an index scan with **no sort step** (0.3 ms locally).
- **Publishing:** after receive or reject is **committed**, the API publishes `{type, section, sample_id}` to `aliquot:live:<lab>:<section>`.
  - **No patient details on the wire.** The page refetches through the normal, permission-checked API.
  - Publishing is best effort: any failure is logged and ignored, so it **never fails the change**.
  - This isn't on the outbox (Stage 9). A lost note costs only a delay, because the 30 s refresh catches up.
- **Ticket:** `POST /v1/realtime/ticket` (signed in, through the proxy) returns a stream URL with a random ticket.
  - The ticket is stored **hashed** in Redis for 60 s and redeemed with `GETDEL`, so it works **once**.
  - It goes in the URL because a browser's EventSource can't send headers. It carries no patient data and dies on first use.
- **Stream:** `GET /v1/realtime/stream?ticket=` is the only cross-origin endpoint (CORS: the web's own address only).
  - It subscribes to the person's own lab and sections.
  - It sends a comment every 15 quiet seconds to keep proxies from closing it.
  - It re-checks the session every 30 s **without counting as activity**, so an open worklist alone never keeps a shared computer signed in (decision 030). It ends when the person is signed out, deactivated or the lab suspended.
  - It closes after 30 minutes; the browser reconnects with a new ticket.
- **Browser:** `useLiveUpdates`:
  - asks for a ticket, opens the EventSource, and refetches the worklist on each change;
  - if live updates are off or drop, it says so ("refreshes every 30 seconds"), refreshes on that timer, and retries after 5, 15, 30, then 60 s.
- **Camera scanning:** "Use camera" on Reception loads @zxing/browser on demand (`next/dynamic`). The picture is read **in the browser**, and the camera stops as soon as a code is read or the panel closes. Video never leaves the device.
- **Settings:**
  - `PUBLIC_API_URL` (API, optional) is where browsers reach the API for the stream. Unset locally, where the request's own address is used.
  - The CI browser job now runs Redis.

## Alternatives considered
- **WebSockets:** two-way, which we don't need. SSE is plain HTTP and reconnects itself.
- **The stream through the web proxy:** long-lived streams on serverless proxies get cut; FRONTEND.md chose direct.
- **Sending the whole row in the event:** that would put patient data in Redis and on a second channel. Refetching keeps one permission-checked path.
- **Joining requests for STAT at read time:** it crosses module tables, and the sort couldn't use one index.

## Consequences
- **Staging needs `PUBLIC_API_URL`** set on Render (the API's https address). Live updates use the same `REDIS_URL` as the sign-in limits.
- Each open worklist holds one Redis connection. That's fine at lab scale; revisit in Stage 16 (load tests).
- Later: verification queue and critical alerts use the same channels (Stages 8 and 10).
