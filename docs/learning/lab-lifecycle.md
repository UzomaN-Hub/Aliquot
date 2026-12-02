# A lab's life: status transitions and growing a Postgres enum

**Where it's used:**
- `apps/api/app/modules/tenants/service.py` (`LAB_ACTIONS`, `change_lab_status`);
- `apps/api/migrations/versions/20261202_0012_close_lab.py`;
- the console's lab page (`apps/web/src/features/console/components/lab-detail.tsx`).

Decision 034.

## 1. A transition table instead of if-statements
A lab is `active`, `suspended` or `closed`. Each action is allowed only **from** certain statuses:

```python
LAB_ACTIONS = {
    "suspend":    ({ACTIVE},            SUSPENDED),
    "reactivate": ({SUSPENDED},         ACTIVE),
    "close":      ({ACTIVE, SUSPENDED}, CLOSED),
    "reopen":     ({CLOSED},            ACTIVE),
}
```

One function reads this table, checks the lab's current status, and either moves it or refuses with a clear message ("This lab is closed. Reopen it first.").

**Why:** the rules sit in one place you can read at a glance. Adding a status later means adding a row, not hunting through `if` branches.

**Without it:** each endpoint grows its own checks, and one of them forgets a case. For example, "reactivate" might quietly wake up a closed lab.

The bench works the same way: samples move awaiting collection → collected → received → … (Stage 6), and that will use the same pattern.

## 2. Adding a value to a Postgres enum
`lab_status` is a Postgres **enum type**, so the database itself refuses any value that isn't in the list. Adding `closed` takes:

```sql
ALTER TYPE lab_status ADD VALUE IF NOT EXISTS 'closed';
```

Two catches:

- **A new value can't be used in the same transaction that added it.** Alembic runs each migration in one transaction, and our CHECK constraint mentions `'closed'`. So the `ADD VALUE` runs inside `op.get_context().autocommit_block()`, which commits it straight away. Without that block, the migration fails with "unsafe use of new value".
- **Postgres can't remove an enum value.** The downgrade therefore leaves `closed` in the type, unused, and turns closed labs back into suspended ones. `IF NOT EXISTS` makes upgrading again safe (CI runs up, down, up).

## 3. Never reuse an address
A closed lab keeps its `slug`. The `UNIQUE` constraint on `labs.slug` then stops any new lab from taking it, with no extra code.

This matters because old patient result links and printed reports contain the address. If a new lab got it, those links would point at a stranger's lab.
