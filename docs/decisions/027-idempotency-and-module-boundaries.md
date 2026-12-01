# 027 — Idempotency for lab writes, and module boundaries checked in CI

**Date:** 2026-12-02 · **Status:** Accepted

## Context
Two Stage 3 rules existed only on paper before Stage 4 adds the first lab writes (staff invites):
- CLAUDE.md: "every write accepts `Idempotency-Key`". Only the console had it (per route, decision 015).
- ARCHITECTURE.md §2: "a module never imports another module's repository or tables", meant to be "enforced by an import-linter check in CI". It wasn't, and four imports already broke it: `auth` and `platform` took `ActorType` from `audit.models`, `auth` took `Role` from `staff.models` and `PublicLab` from `tenants.repository`.

## Decision
**Idempotency (new module `idempotency`)**
- Table `idempotency_keys` (migration 0007). Lab-owned: `lab_id`, a composite FK to users, RLS enabled and forced, SELECT and INSERT only. The primary key is (lab, person, key), so one person's key never collides with a colleague's.
- `idempotency.run_once(session, claims, key, request_hash(body), action)` runs inside the write's own transaction. A repeat with the same key and body returns the stored answer; the same key with a different body gets `422 idempotency_key_reused`; no key means the write runs every time.
- **A helper, not a middleware.** The stored answer must commit in the same transaction as the write. A middleware runs outside the route's transaction, so a crash between the two could leave a write without its answer, or the other way round.
- **Two copies arriving together:** a transaction-level advisory lock on (lab, person, key) makes the second copy wait, then find the first one's answer. A test proves it fails without the lock. (The console's helper doesn't have this yet; it gets it when next touched.)
- `stored_copy=` leaves one-time secrets (invite links, recovery codes) out of what's kept, so a replay never hands them out again.
- `IdempotencyKey` header dependency (8–200 characters) in `idempotency/dependencies.py`.
- Old keys are cleaned up by a scheduled job once Celery Beat exists. There's an index on `created_at` for it.

**Module boundaries**
- **import-linter** (dev tool), with rules in `apps/api/pyproject.toml`: one "forbidden" contract per module (no other module's `repository` or `models`), plus "core never depends on a module". Indirect imports are allowed: `auth → audit.service → audit.models` is exactly the intended path.
- Shared names are re-exported by their owner's service (`audit.service.ActorType`, `staff.service.Role`, `tenants.service.PublicLab`). The four violations are fixed.
- CI's API job runs `uv run lint-imports` after mypy. A deliberate violation was tried and caught, with the file and line named.

## Alternatives considered
- **A generic replay middleware:** easy to add, wrong for the reason above.
- **A unique constraint only (no lock):** the second copy would crash on the insert with a 500 instead of getting the answer.
- **Wildcard contracts (`app.modules.*.models`):** would also forbid a module its own models. Explicit lists are longer but obvious. The list is regenerated when a module, repository or models file is added.

## Consequences
- Every Stage 4 write (invite staff, edit roles, deactivate) uses `run_once` from day one.
- Adding a module means adding it to the import-linter lists in the same PR (comment in `pyproject.toml`).
