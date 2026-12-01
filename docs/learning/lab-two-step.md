# Two-step sign-in for lab staff

**Decision 024.** The console's 2FA, reused for lab staff, with three new ideas: 2FA that depends on your role, a challenge token tied to one lab, and recovery codes handed out at setup.

## What two-step sign-in is
Something you **know** (password) plus something you **have** (your phone). The phone runs an authenticator app that turns a shared secret plus the current time into a 6-digit code every 30 seconds (TOTP, RFC 6238). A stolen password alone no longer gets anyone in. The console note `account-security.md` and decision 015 explain the TOTP details: clock drift, no replays and the 5-try lock.

## 2FA that depends on your role
Managers and Chief Scientists can invite staff, change prices and release results, so they **must** use it (ARCHITECTURE.md §9). Others use it when the lab requires it of them (`users.totp_required`) or when they turned it on themselves.

The rule lives in one place, `StaffAccount.needs_two_step` in `apps/api/app/modules/staff/service.py`. The sign-in service asks it after the password is right.

## No token until both steps pass
After a correct password, someone who needs 2FA gets **no session**: no access token and no refresh cookie. They get a **challenge** instead, a 5-minute JWT that only says "this person passed the password step at this lab".

Why not hand out a session and block pages until the code is in? Every API route would have to remember to check "did they finish 2FA?". Forget one route and a password alone opens it. With no token at all, there's nothing to forget.

## A challenge tied to one lab
The challenge JWT carries:
- **its own audience** `lab-mfa`. It can't be used as an access token (audience `lab`) or as the console's challenge (`platform-mfa`), and the reverse holds too. PyJWT refuses a token whose audience doesn't match.
- **the lab id.** `/auth/verify` is called with the lab's address, and the service refuses the challenge if that lab isn't the one inside it. This is CLAUDE.md's tenancy rule: the lab comes from something we signed, not from the URL alone.

Where: `create_lab_mfa_challenge` / `decode_lab_mfa_challenge` in `apps/api/app/core/security.py`; `_open_challenge` in `apps/api/app/modules/auth/service.py`.

## Setup: nothing saved until the phone proves it
The first time, step 1 makes a new secret and puts it, **encrypted**, inside the challenge, next to the QR code. Only when a correct code comes back does the secret go into `users.totp_secret_enc`. Someone who closes the tab halfway leaves no half-set-up 2FA behind.

## Recovery codes at setup
Labs don't have a My account page yet (Stage 4), so the codes are handed out when 2FA is turned on: ten codes, shown once, and the page won't continue until you tick "I've saved these codes". Without them, a lab whose only Manager breaks their phone would have nobody able to let them back in. Super-admins can't touch staff accounts (decision 015).

The codes live in `recovery_codes`, a lab-owned table. Like every lab table it has `lab_id`, a composite foreign key to `users (lab_id, id)`, RLS enabled and forced, and no DELETE grant (migration `20261201_0005_lab_two_step.py`).

## Who owns what (module boundaries)
The 2FA columns live on `users`, which belongs to the **staff** module. The rules (5 tries, 15 minutes, which step is next) belong to **auth**. Auth never touches the users table itself. It calls `staff.lock_two_step`, `record_two_step_failure` and `record_two_step_success`. The recovery codes table belongs to auth.

## Tests
- `apps/api/app/modules/auth/tests/test_two_step.py` has 19 tests. They cover:
  - who needs a code, and that setup saves nothing early;
  - recovery codes: hashed, used once, kept inside their lab under RLS;
  - replays, the lock, and challenges from another lab or from the console.
- `apps/web/src/features/auth/components/sign-in-form.test.tsx`: each step and its states.
- `apps/web/e2e/lab-two-step.spec.ts`: a Tavnit Manager sets up 2FA in a real browser, then signs in with a code and with a recovery code. `e2e/console.spec.ts`: a brand-new lab's Manager signs in with 2FA, which is the Stage 3 gate.
