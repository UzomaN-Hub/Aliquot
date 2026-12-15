# The microbiology workbench: versions and "someone saved first"

**Where:** `apps/api/app/modules/micro/service.py` (`save_work`, `ready`), `apps/web/src/features/micro/components/workbench.tsx`, migration `0028_micro_work`. Decision 057.

## A worksheet saved as versions
A culture is recorded over days. Each **Save work** stores the *whole* worksheet as a new row in `micro_versions` (version 1, 2, 3…). Old versions are never changed: the database gives the app no UPDATE or DELETE right on that table, so even a bug can't rewrite history. `micro_reports.current_version` says which version is current.

Why the whole worksheet each time? Because it's read and verified as a whole, and "what did we know on day one?" is simply version 1.

## Optimistic concurrency ("someone saved first")
Two scientists open the same culture. A saves; B, still looking at the old screen, saves too. Without a check, B's save would quietly replace A's reading.

The fix is called **optimistic concurrency**: assume collisions are rare, but detect them.
1. The screen remembers which version it showed (`expected_version`).
2. On save, the server compares it with the current version (the row is locked while it checks).
3. If they differ, it refuses with `409 changed`: "Someone saved this test since you opened it. Reload to see their work first."

"Pessimistic" locking (marking the sample as being edited) is the alternative, but a lock left behind by a closed tab blocks everyone. The version check costs nothing until two people really collide.

## Names copied by the server (decision 058)
An organism or antibiotic picked at the bench is sent as an id. On every save the server looks it up in the lab's own list, refuses ids that aren't the lab's, and copies the **name** into the worksheet. Why copy? Because a report must say what the list said when the work was done, even if the Manager renames or retires the entry later. And the browser's own idea of the name is never trusted.

## Trimming text: on save, not on every key
The fields keep exactly what you type and trim only when saving. Trimming on each keystroke removed the space you just typed, so "20-25 /HPF" became "20-25/HPF". The workbench screen test caught it.

## Try it
Stark Labs (after a reseed): sign in as the Microbiology scientist → Reception → receive an `…-MB1` urine → Worklist → the barcode → record day one → Save work. Set the culture result → Save work → Send for verification.
