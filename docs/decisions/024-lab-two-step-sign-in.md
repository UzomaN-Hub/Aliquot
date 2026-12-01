# 024 — Two-step sign-in for lab staff

**Date:** 2026-12-01 · **Status:** Accepted (reuses decisions 013, 015 and 023)

## Context
Stage 3's gate is "Manager signs in with 2FA". ARCHITECTURE.md §9 says 2FA (TOTP) is available to all staff and **required for Managers and Chief Scientists**: they invite staff, change the catalogue, verify and release results. Until now only super-admins had it (decision 015). Labs have no My account page yet (Stage 4), so a lab Manager who loses their phone needs a way back in from day one, even if they are the lab's only Manager.

## Decision
- **Who:** a person needs the code step when any of these is true: they are a Manager or Chief Scientist, `users.totp_required` is set (for a Manager to require it of others later), or they already turned 2FA on. Lab Scientists and Front Desk without 2FA sign in with the password alone, as before.
- **Sign-in becomes two steps** when 2FA applies, with the same shape as the console:
  - `POST /auth/sign-in` checks the password. If 2FA applies, it answers `{step: "verify" | "setup", challenge}` with no tokens and no cookie. If not, it answers the session as before (`step: "done"`).
  - The challenge is a 5-minute JWT with its **own audience** (`lab-mfa`) carrying the user and the **lab**. It can't open the console's challenge step or a lab API, and a challenge from one lab is refused at another lab's address.
  - First time (`setup`): a new secret, encrypted with the same Fernet key, rides inside the challenge until a code from the phone confirms it. Nothing is saved before that.
  - `POST /auth/verify` takes the code. `POST /auth/recover` takes a recovery code instead.
- **Recovery codes are handed out at setup.** When the first code confirms the phone, the answer carries ten recovery codes, shown once. The page won't continue until the person ticks "I've saved these codes", then it opens the lab. Same format, storage (SHA-256) and single use as decision 023.
- **Same protections as the console:** one step of clock drift either side, a code can't be used twice (`totp_last_step`), five wrong codes lock code entry for 15 minutes. Wrong recovery codes count toward the same lock.
- **Storage:** migration 0005 adds `totp_last_step`, `totp_failed_attempts`, `totp_locked_until` to `users`, and a new lab-owned table `recovery_codes` (`lab_id`, composite FK to users, RLS enabled and forced, the one tenant policy, a partial index on usable codes). The app role gets SELECT, INSERT, UPDATE only.
- **Audit**, in the same transaction: `auth.2fa_enabled`, `auth.sign_in` (after the code), `auth.code_failed`, `auth.sign_in_recovery_code`, `auth.recovery_code_failed`. Codes are never logged.
- **Later (Stage 4, with staff management):** lab My account (change password, devices, new phone, new recovery codes) and a Manager resetting someone else's 2FA.

## Alternatives considered
- **Keep 2FA console-only until Stage 4:** fails the Stage 3 gate, and Managers would hold full lab access on a password alone.
- **No recovery codes until My account exists:** a single-Manager lab whose phone breaks would be locked out with nobody inside to help, and super-admins can't touch staff accounts (decision 015).
- **Return a session first and enforce 2FA on each request:** a half-signed-in token is easy to misuse by mistake. No token until both steps pass is simpler to reason about.
- **A shared "2FA" module for console and labs:** the TOTP helpers are shared from `app/core`, but the two flows run as different database roles against different tables, so each module keeps its own service.

## Consequences
- Managers and Chief Scientists need an authenticator app on their first sign-in. The setup screen names common apps.
- The web sign-in form now has steps (password → code or setup → recovery codes) like the console.
- The recovery-code list is shared by the console and lab pages (`components/patterns/recovery-codes.tsx`).
- Losing the phone and every recovery code still needs Stage 4's Manager reset. A lab's only Manager in that position would need a database fix until then; we accept this for the demo stage.
