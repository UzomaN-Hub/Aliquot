# The audit log screen: keyset paging and plain-language history

**Where it's used:**
- `apps/api/app/modules/audit/` (`service.browse`, `repository.page`, `router.py`);
- `apps/web/src/features/audit/`;
- migration `20261207_0020_audit_screen_index.py`.

Decision 044.

## What the audit log is
Every change in Aliquot writes one row to `audit_log` **in the same transaction** as the change: who, what, when, and the before/after. Either both are saved or neither, so the log can't miss a change or record one that didn't happen. The database gives the app no UPDATE or DELETE permission on it, so history can't be rewritten, even by a bug. This screen is the first way to *read* it.

## Who sees what
- **Manager:** everything in their lab, including before/after values and IP addresses.
- **Chief Scientist:** results and samples of their own sections only. No IPs, no "before".
- Everyone else: nothing. The API answers 403.

## Keyset paging (instead of "page 3 of 40")
The usual way to page is `OFFSET 100 LIMIT 50`: "skip 100 rows, give me the next 50". Two problems:
- **It gets slower the deeper you go.** To skip 100,000 rows, the database still reads them.
- **It skips or repeats rows** when new entries arrive while you're reading.

**Keyset paging** remembers the last row you saw (its time and id) and asks for "the next 50 *older than that*":

```sql
WHERE (at, id) < (:last_at, :last_id) ORDER BY at DESC, id DESC LIMIT 51
```

With an index in exactly that order (`lab_id, at DESC, id DESC`), every page costs the same, however deep. We fetch 51 rows: if the 51st exists, there's another page, and the cursor is the 50th row.

## Partitioned tables
`audit_log` is split into one table per month (partitions). An index created on the parent table is created on every partition, including future ones, so the migration is a single line.

## Plain words
Action codes like `result.released` are for code. The screen shows "Verified and released results", from `ACTION_LABELS` in `audit/service.py`. When you add a new audited action, add its label there too.

**Try it:** as the Manager, open the menu → **Audit log** → Area "Staff and sign-in" → **Show**. Open **Details** on a row to see exactly what was recorded.
