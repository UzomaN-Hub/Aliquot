# 040: The outbox and the background worker

**Date:** 2026-12-06 · **Status:** Accepted

## Context
CLAUDE.md: "Messages, PDFs and other side effects go through the outbox and Celery, never inside a request." ARCHITECTURE.md §10 asks for the following:
- idempotent jobs;
- 3 retries with backoff, then "failed";
- two queues, so a report never delays a critical alert.

Stage 9 needs this first. A released result must turn into a PDF, and in Stage 10 into WhatsApp and SMS messages, without slowing the Chief Scientist's click and without being lost if something fails.

Two traps the design must avoid:
- **Send before commit.** The message goes out, then the transaction rolls back, and the patient is told about a result that doesn't exist.
- **Commit then send.** The process dies between the two, and the patient is never told.

## Decision
- **Outbox table (migration 0017).**
  - A change that needs a side effect calls `outbox.emit(session, lab_id, type, payload)` inside its own transaction, so the event commits with the change or not at all.
  - Payloads carry **ids only**. The handler reads everything else fresh, under the lab's RLS.
  - Event types are listed in `outbox.service.QUEUES` with their queue. The worker's `HANDLERS` table must cover every one; a test checks this.
- **First events:**
  - `results.released` on verify and release;
  - `results.amended` on amend.

  They have no handlers yet and are marked done. The PDF slice adds the first handler.
- **Picking events up:**
  - After commit, the API **nudges** the worker by sending a relay task to Redis. This is best effort: errors are logged, and the request never fails because of it.
  - **Celery Beat** also runs the relay every 30 s, so a lost nudge or a dead worker only delays an event.
- **Relay (runs on `critical`):**
  - It calls `outbox_claim_due(limit, lease)`, a narrow `SECURITY DEFINER` function. It is the only cross-lab read the app role has, and it returns ids, lab ids and event types, nothing else.
  - It **leases** each event for 5 minutes by moving `available_at`, then sends one process task per event to that event's queue.
- **Process:**
  - It opens the **event's lab transaction**, locks the row with `FOR UPDATE SKIP LOCKED` and runs the handlers.
  - It marks the event `processed_at` in **the same transaction**, so the handler's database changes and "done" commit together.
  - A second copy of the task finds nothing to do (`skipped`).
- **Failure:**
  - The handler's changes roll back. The attempt is recorded in a fresh transaction, and the event is due again after **30 s, 2 min, then 8 min**.
  - After the 4th try it is marked `failed_at` and waits for a person, not the sweep. The lab's delivery screen (later) shows it with Retry.
  - `last_error` keeps the exception's **class name only**. Our own `EventError` messages, written to be safe, are kept in full. A raw message could contain a name or a value.
- **Permissions:**
  - The app may move an event along (`available_at`, `attempts`, `processed_at`, `failed_at`, `last_error`).
  - It can't change `event_type` or `payload`, and it can't delete events (column-level grants).
- **Celery set-up (`app/core/jobs.py`):**
  - Redis is the broker, with no result backend.
  - `acks_late` means a job leaves the queue only once finished, and prefetch is 1.
  - Publishing times out after 2 s, so a nudge never hangs a request.
  - **Each queue has its own routing key.** Without one, both queues bound to `default`, and every job would have landed in both and run twice. A smoke test caught this; a unit test now guards it.
  - The worker keeps **one event loop per process**, so pooled database connections are reused across tasks.

## Alternatives considered
- **Send straight from the request after commit:** loses work when the process dies or the provider is slow, and it makes the Chief Scientist wait for WhatsApp.
- **FastAPI `BackgroundTasks`:** runs in the API process after the response. It has no retries and no persistence, and it dies with a redeploy.
- **Polling only (Beat every few seconds, no nudge):** simpler, but adds up to that delay to every critical alert, and runs the relay constantly. Nudge plus sweep gives instant delivery with a safety net.
- **A worker database role with `BYPASSRLS`:** one role that sees every lab's clinical data. The definer function exposes three columns of one table instead, and real work still happens under the lab's RLS.
- **Celery's own retries (`autoretry_for`):** the retry state would live in Redis, not next to the event. Keeping attempts and errors in the outbox row means the lab can see them, and a Redis restart loses nothing.

## Consequences
- Locally the worker and Beat are two extra terminals (CLAUDE.md commands). On Windows the worker uses `--pool=solo`, one task at a time, which is fine for development.
- Staging has no worker until the paid Render worker is added (COSTS.md, Stage 15). Until then events wait in the outbox and are processed when it arrives.
- One worker listens to both queues. In production it runs several processes, so a long PDF never blocks critical work. A dedicated `critical` worker can be split out later without code changes.
- Processed events are kept. Pruning old done events (e.g. after 90 days) is a later scheduled job.
