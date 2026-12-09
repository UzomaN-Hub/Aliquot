# Background jobs: the outbox, Celery and Beat

**Where it's used:**
- `apps/api/app/modules/outbox/` (emit, claim, process, retries);
- `apps/api/app/core/jobs.py` (the Celery app, queues, Beat schedule);
- `apps/api/app/workers/` (the tasks Celery runs, and which handler takes which event);
- `apps/api/migrations/versions/20261206_0017_outbox.py`;
- `results/service.py` `verify` and `amend` (the first events).

Decision 040.

## The problem
Tunde clicks **Verify and release**. Three things should follow:
- a PDF report is made;
- the patient gets a WhatsApp message;
- the doctor gets one too.

Making a PDF takes seconds, and WhatsApp can be slow or down. Tunde shouldn't wait for any of it, and none of it may be lost.

## 1. A worker
**What:** a separate program, running beside the API, that does slow jobs. The API says "please do this" and answers Tunde straight away; the worker does it a moment later.

**Without it:** every slow job happens inside the click. A WhatsApp outage would make releasing results fail.

## 2. Celery, Redis and queues
**What:** **Celery** is the Python library for workers. The API puts a small message ("run `outbox.process` for event 42") into **Redis**, which acts as the post box, and the worker takes messages out and runs them.

**Queues** are separate piles in the post box. We have two:
- `critical`: the outbox relay now, critical-value alerts later;
- `default`: PDFs, ordinary messages, reports.

A pile of 50 PDFs never stands in front of a critical potassium alert.

**A trap we hit:** each queue needs its own **routing key** (the address on the envelope). Without one, both queues had the same address, `default`, so every job would have been delivered to both piles and run twice. The worker's start-up banner showed it (`key=default` on both lines). Now `test_each_queue_has_its_own_routing_key` guards it.

## 3. The outbox pattern
The hard part isn't running jobs; it's **never sending something wrong and never forgetting**:
- **Send, then save:** the message goes out, then saving fails. The patient is told about a result that doesn't exist.
- **Save, then send:** saving works, then the server restarts before sending. The patient is never told.

**The fix:** don't send at all during the click. Write a row in the `outbox` table, *"results.released for sample X"*, **in the same transaction** as the release. Either both are saved or neither is. The worker then reads the outbox and does the work.

```python
await outbox.emit(session, claims.lab_id, "results.released", {"sample_id": str(sample.id)})
```

The payload holds **ids only**. When the job runs, it reads the patient and results fresh, under the lab's row-level security. No names or values sit in the outbox or in Redis.

## 4. How an event travels
1. **Emit:** written with the change.
2. **Nudge:** after the commit, the API drops a "go and look" message in Redis. If Redis is down, nothing breaks; see step 3.
3. **Beat:** Celery's clock. Every 30 s it starts the same relay anyway. This is the safety net for a lost nudge or a crashed worker.
4. **Relay:** calls `outbox_claim_due`, which finds waiting events in every lab and **leases** them for 5 minutes, so the next sweep doesn't hand them out again. It then sends one `outbox.process` job per event, on the right queue.
5. **Process:** opens the event's **lab** transaction, locks the row, runs the handlers and marks the event done, all in one commit.

## 5. Idempotent: safe to run twice
Jobs *will* sometimes run twice: a worker dies after the work but before telling Redis it finished, or two sweeps race. So every job must be **idempotent**, meaning running it again changes nothing.

Here, processing locks the row and only acts if the event still waits (`processed_at IS NULL`). The second copy finds it done and returns `skipped`. Handlers that talk to the outside world (WhatsApp, in Stage 10) will use a business key such as `alert:{id}:level:2`, so the provider never gets the same message twice.

## 6. Retries with backoff
If a handler fails:
- its database changes roll back;
- the attempt is counted;
- the event comes back after **30 s, then 2 min, then 8 min**. Waiting longer each time ("exponential backoff") gives a struggling service room to recover instead of hammering it.

After the 4th try the event is marked **failed** and waits for a person (a Retry button comes later).

The error kept on the row is just the exception's class name, e.g. `RuntimeError`. Raw error messages can contain a patient's name or a value, and those never go into logs or error fields.

## 7. One narrow door across labs
The worker has no lab of its own, yet must find events in every lab. Giving it a role that bypasses row-level security would let it see every lab's clinical data. Instead, one `SECURITY DEFINER` function, `outbox_claim_due`, returns just three columns: event id, lab id and event type. Everything after that runs inside the event's own lab, under RLS. It's the same idea as `public_lab_by_slug` for the sign-in page.

## 8. Running it locally
From `apps/api`, with Docker's Redis running, in two extra terminals:

```powershell
uv run celery -A app.workers worker --pool=solo -l info
uv run celery -A app.workers beat -l info
```

`--pool=solo` runs one job at a time in a single process. On Windows that's required, because Celery's default pool relies on a Unix feature (`fork`). On Render (Linux) the worker runs several processes.

**Try it:** release a sample. The worker terminal shows `outbox.relay … succeeded: 1`, then `outbox.process … 'done'`.

## 9. Timers that survive restarts: critical-alert escalation
A critical alert must move on if nobody acknowledges it in 15 minutes (FLOWS §6, decision 045). The tempting way is a job scheduled 15 minutes ahead ("run this at 10:57"). But that timer lives only in Redis: restart Redis or lose the message, and the alert silently never escalates. For a critical potassium, that's unacceptable.

We use **a deadline column plus a sweep** instead:
- each open alert stores `next_escalation_at` in the database;
- Beat runs `alerts.sweep` every 60 seconds on the `critical` queue;
- the sweep asks for alerts past their deadline (a small partial index makes this instant), locks each one, checks again that it is still open and overdue, raises its level and sets the next deadline.

If the worker is down for 10 minutes, the next sweep simply finds everything overdue and catches up. Nothing is lost, and the deadlines can be seen and tested (`app/modules/alerts/tests/test_alerts.py` moves a deadline into the past and runs the sweep).

Where to look: `alerts/service.py` (`results_saved`, `escalate_due`, `acknowledge`), `core/jobs.py` (the `alerts-sweep` schedule), `workers/tasks.py` (`sweep_alerts`).
