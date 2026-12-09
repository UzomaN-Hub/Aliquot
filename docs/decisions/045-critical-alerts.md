# 045: Critical value alerts and escalation

**Date:** 2026-12-08 · **Status:** Accepted

## Context
FLOWS §6: a critical result is sent to the requesting doctor at once. If it isn't acknowledged in 15 minutes it goes to the section's Chief Scientists (with an in-app banner), and after another 15 minutes to the Manager. Any acknowledgement stops it, and the timings are a lab setting. ROLES.md: Chief Scientists and the Manager acknowledge.

WhatsApp and SMS are paused while Uzoma decides how labs connect their own accounts. Everything except the sending can be built now: raising alerts, climbing levels, acknowledging, the page and the banner.

## Decision
- **Raised on save, in the same transaction.** When results are saved or amended, every current result flagged **CH or CL** that has no alert yet opens one. Each alert points at its result row; results are never edited, so the value it alerts about can't change underneath it.
- **One alert per result version.** Saving the same value again adds nothing. A *different* critical value (e.g. amended 1.9 → 2.1, both CL) is a new version, so it opens a new alert: the doctor should hear the corrected critical value.
- **Withdrawn, not deleted.** If a value is corrected so it's no longer critical, its open alert is closed as `withdrawn`, with an audit entry.
- **Levels:** 1 the requesting doctor, 2 the section's Chief Scientists, 3 the Manager.
  - An alert starts at level 1 only if the doctor can be reached by a message. Until Stage 10 messaging exists nothing can, so alerts start at level 2. `_doctor_reachable` is the single switch.
- **Escalation.**
  - A Celery Beat job (`alerts.sweep`, every 60 s, `critical` queue) finds overdue open alerts through `critical_alerts_due`, a definer function that returns ids and labs only.
  - It locks and re-checks each alert inside its lab, then raises the level by one and sets the next deadline. Level 3 has no further deadline.
  - Each step is audited (actor: system) and emits an outbox event (`alerts.raised`, `alerts.escalated`, critical queue), where Stage 10 will attach WhatsApp and SMS.
  - The minutes come from `labs.settings.escalation_minutes`: default 15, kept between 5 and 120.
- **Acknowledge.**
  - A Chief Scientist of the section, or the Manager, records **how** it was handled ("Phoned Dr Adeyemi at 10:42"). That stops the escalation, and is audited and idempotent.
  - A second acknowledgement is refused ("already closed").
  - In Nigerian labs the usual path today is a phone call from the bench, so the record of the call is the acknowledgement. The doctor's own acknowledge link (PAGES 37) comes with messaging.
- **Who sees what.**
  - The alerts page (PAGES 10) is for Chief Scientists (their sections) and the Manager (all). Lab Scientists and Front Desk get 403.
  - The **banner** on every page counts the open alerts that have *reached you*: a Chief Scientist from level 2, the Manager from level 3. It has no dismiss; it leaves when the alert is acknowledged.
  - The banner checks every 30 seconds, and immediately after you save, verify or amend results.
- **Permissions:**
  - the app may update only the status, level, deadline and acknowledgement columns;
  - the result, sample and parameter can't be rewritten, and alerts can't be deleted.

## Alternatives considered
- **Raise on release instead of on save:** a critical potassium shouldn't wait for verification. Phoning criticals promptly is standard practice, and FLOWS says "saved".
- **One alert per parameter, updated in place:** loses which value was alerted and acknowledged. Alerts would need versioning; per-result alerts get it for free.
- **Celery countdown tasks per alert (an "ETA" job):** a timer living in Redis disappears with a restart. A deadline column plus a sweep every minute survives anything, and is easy to see and test.

## Consequences
- Stage 10 messaging attaches senders to `alerts.raised` and `alerts.escalated`, fills `alert_deliveries`, turns on level 1, and adds the doctor's acknowledge link.
- On staging, escalation waits for the worker (Stage 15). Alerts still open at level 2 and show on the banner and page; they just don't climb.
- The "closed in the last 7 days" list has no index of its own. Critical alerts are few per lab; revisit if a large lab's page slows.
