# 025 — Staff who leave are out at once

**Date:** 2026-12-01 · **Status:** Accepted (extends decisions 013 and 019 to labs)

## Context
Uzoma asked: when someone is fired, how do we make sure they can't get back in? Deactivated staff already couldn't sign in or refresh. But a lab access token is a signed JWT that stays valid for 15 minutes, and lab routes only checked the signature. So a person with a tab already open could keep using it for up to 15 minutes after being deactivated, signed out everywhere, or after their lab was suspended. Once patient data exists (Stage 5), that window is a real leak. The console closed the same gap in decision 019.

## Decision
- **Every signed-in lab request checks three things** after the signature: the session is live (not revoked, and belongs to the person in the token), the person is active, and the lab is active. If any fails: `401 session_ended`, and the web app goes to sign-in. The check is three primary-key lookups in one lab-scoped transaction, in `auth.service.require_live_session`, called from the `CurrentUser` dependency, so no route can forget it.
- **Leaving is one action with fixed rules** (FLOWS.md §11, built with the Staff pages in Stage 4): deactivate → every session ends, unused recovery codes and open invite or reset links are cancelled, all in the same transaction as the audit entry with a reason. Records are never deleted, and their name stays on everything they did. You can't deactivate yourself or the lab's last active Manager. Reactivating needs a new password link and a fresh 2FA setup.
- Changing someone's roles or sections also ends their sessions (ARCHITECTURE.md §9), because the token carries roles.

## Alternatives considered
- **Shorter access tokens (e.g. 1 minute):** shrinks the window but never closes it, and makes the app refresh constantly.
- **A Redis deny-list of revoked sessions:** fast, but a second source of truth that can drift from the database, and Redis isn't on the request path yet.
- **Check only on sensitive routes:** someone will forget a route. One dependency for all of them can't be forgotten.

## Consequences
- Each signed-in request costs three tiny indexed lookups (well under a millisecond on a warm connection).
- Deactivation, "sign out everywhere", role changes and lab suspension all take effect on the next click.
- The web app needs the console's rule: refresh and retry only on `not_signed_in` / `token_expired` / `session_ended`, then send the person to sign-in if the refresh fails too (arrives with the first lab data screen).
