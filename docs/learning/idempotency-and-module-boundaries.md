# Idempotency and module boundaries

**Decision 027.**

## Idempotency: "doing it twice is the same as doing it once"
A request can arrive twice: someone double-clicks, or the network drops the answer and the browser retries. For "add a staff member" or "record a payment", running twice means two staff rows or a double payment.

The fix: the browser sends a random **`Idempotency-Key`** header with each write (and the same key on a retry). The API remembers the key and the answer:
- **New key:** do the write, store the answer under the key.
- **Same key, same body:** don't do it again, return the stored answer.
- **Same key, different body:** a bug in the client, so refuse it (`422 idempotency_key_reused`).

Where: `apps/api/app/modules/idempotency/service.py` (`run_once`, `request_hash`), table `idempotency_keys` (migration 0007).

**Why it lives inside the write's transaction.** The write and its stored answer must both happen or neither. If the write committed and then the server crashed before saving the answer, a retry would write again. A middleware wraps the request from outside, so it can't share the transaction. A helper called inside it can.

**Two copies at the same moment.** Both look for the key, both find nothing, both write. To stop that, `run_once` first takes a Postgres **advisory lock** on (lab, person, key): a lock on a made-up name rather than a row, released when the transaction ends. The second copy waits, then finds the first one's answer. `test_two_copies_arriving_together_write_once` fails if you remove the lock; we tried.

**Secrets aren't replayed.** If the answer holds something shown once (an invite link, recovery codes), `stored_copy=` keeps a version without it.

## Module boundaries: why "only through the service"
Each module (`auth`, `staff`, `tenants`, …) owns its tables. Other modules call its **service** functions and never reach into its `repository` (SQL) or `models` (tables). That keeps each module's rules in one place, and later lets a module move to its own service without rewriting its neighbours (ARCHITECTURE.md §2).

A rule on paper gets broken by accident. We found four imports that broke it already. So **import-linter** now checks it on every CI run:
```
uv run lint-imports          # pip world: pip install import-linter, then lint-imports
```
The rules are in `apps/api/pyproject.toml` under `[tool.importlinter]`, one per module. A name other modules need (like `Role`) is **re-exported** by its owner's service: `from app.modules.staff.models import Role as Role`. The `as Role` tells mypy the re-export is on purpose.

What a break looks like:
```
auth uses other modules only through their services BROKEN
-   app.modules.auth.schemas -> app.modules.staff.models (l.7)
```

## Tests
- `apps/api/app/modules/idempotency/tests/test_idempotency.py`: replay, different body, no key, per person, two at once, RLS.
- CI step "Module boundaries (import-linter)".
