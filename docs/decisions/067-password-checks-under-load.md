# 067: Password checks under load: off the event loop, a few at a time

**Date:** 2026-12-19 · **Status:** Accepted

## Context
The first login-storm run (decision 065: 10,000 sign-ins in 60 s) failed badly:
- 2,643 attempts timed out after 30 s, and only 174 got a clean "too many attempts" (429).
- Colleagues who were already signed in couldn't load their screens either.

The cause was **Argon2** (decision 013), which takes about 50–100 ms of CPU on purpose:
- It ran **on the event loop**, the one thread that serves every request, so each check froze the whole API.
- It ran **inside an open database transaction**, holding a pooled connection while hashing.
- **Nothing limited how many checks could wait.**

An attacker could have used this to lock every lab out with a flood of sign-ins.

## Decision
- **Off the loop:** every Argon2 hash and check runs on a worker thread (`asyncio.to_thread`) through `check_password` / `make_password_hash` in `core/security.py`.
- **A few at a time:** at most one check per CPU core (`PASSWORD_SLOTS`) runs at once. A request that can't get a slot within **2 s** gets an immediate **429 `sign_in_busy`**: "Many people are signing in right now. Try again in a few seconds." This is load shedding.
- **Slot before transaction:** lab and console sign-in take their slot *before* opening a database transaction, so waiting attempts hold no connection.
- **Re-entrant:** inside a slot, the helpers don't ask again (a context variable), so nested calls can't deadlock.
- Every password call site moved: lab sign-in and rehash, accepting an invite, console sign-in, console invite, console password check, console password change.

## Alternatives considered
- **More processes or instances.** It raises the ceiling, but a storm still finds it; shedding is needed at any size. (Instances for 10,000 logins a minute are part of the scaling plan in performance.md.)
- **A cheaper hash.** It would weaken every stored password to survive an attack that rate limiting already answers.
- **A queue with no limit.** That's what we had: everyone waits, nobody is served.

## Consequences
- A storm now produces quick 429s, and the rest of the lab keeps working (verified by rerunning the login storm on CI).
- A real person who hits a busy moment sees a plain message and succeeds a few seconds later.
- Tests: `core/tests/test_password_slots.py` (the loop stays free during a check; extra checks get a quick 429; a held slot isn't asked for again; real Argon2 still tells right from wrong).
