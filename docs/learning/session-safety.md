# Session safety on shared computers

**Decision 030.**

## Why a new tab was already signed in
The session lives in a **cookie** the browser holds. Every tab of the same browser shares it, so opening a copied address in a new tab finds you signed in, the same as Gmail. The address itself carries no secret: in another browser or a private window it goes to the sign-in page. Test: `e2e/lab-session-safety.spec.ts`, "a copied link opens nothing in another browser".

## Three rules for shared lab computers
1. **5 quiet minutes sign out** (decision 070; it was 15). When a tab comes back, the time is checked *before* a mouse movement counts, so a sleeping laptop can't keep yesterday's screen readable. Enforced twice:
   - **Server:** every request checks `last_used_at` and refuses (and revokes) a session idle too long (`require_live_session` in `apps/api/app/modules/auth/service.py`). Activity is written at most once a minute, so busy screens don't hammer the database.
   - **Browser:** `useIdleTimeout` (`apps/web/src/lib/auth/use-idle-timeout.ts`) watches keys, clicks, scrolling and touches. A minute before the end, `IdleWarning` offers "Stay signed in". While someone types without saving, it pings the server every few minutes so the server agrees they're active.
2. **Closing the browser signs out.** A cookie without `Max-Age`/`Expires` is a **session cookie**: the browser drops it when it closes. The server's 7-day cap still stands.
3. **One tab signs out, every tab signs out.** `BroadcastChannel` is a browser feature that lets tabs of the same site send each other messages (`apps/web/src/lib/auth/session-sync.ts`).
   - Messages are only signals ("signed out, because idle"), never tokens or patient data.
   - A tab hears its own messages too, so each message carries the tab's id and a tab ignores its own.

## Closing every tab (decision 051)
Closing the browser drops the cookie, but people close the *tab*. So a page that opens with no session in memory asks first: is this lab still open? (`apps/web/src/lib/auth/open-tabs.ts`)
- **Reload:** just before a tab leaves, the `pagehide` event writes the time to `sessionStorage`. That storage belongs to one tab and survives its reloads. Under 10 seconds old means "this tab, reloading".
- **Another tab:** the new page asks "anyone open?" on a `BroadcastChannel`; a signed-in tab answers at once.
- **Neither:** the page signs out on the server (the refresh token is revoked) and shows sign-in. The cookie still in the browser is now worthless.

## Kept pages and leaks (decision 051)
Next.js 16 with Cache Components keeps visited pages alive in memory (React `<Activity>`), *with what was typed in them*, so Back is instant. That's why the sign-in form came back pre-filled after sign-out. Two fixes: leaving the app is a **full page load** (`window.location.replace`), which empties the page's memory; and after sign-in the form is **unmounted**, so no password or code sits in a hidden page.

## A race we hit (and the fix)
After a sign-out, two parts of the app redirected at once: the sign-out code ("go to sign-in, reason idle") and the session gate ("no session: try a refresh"). In one run the refresh came back first and put the person on the home page. Now the session store records **why** the session ended, and only the gate redirects, never refreshing an ended session. One owner per job.

## The shared clock
Each tab writes "last activity" (a timestamp) to `localStorage` key `aliquot-activity:lab:<slug>`. Every tab reads the newest value, so working in tab A keeps tab B alive. Without the shared clock, tab B would time out and sign A out too.

## Tests
- API: `test_five_idle_minutes_end_the_session_refresh_included`, `test_working_keeps_the_session_alive`, `test_activity_is_written_at_most_once_a_minute`, the cookie tests (lab and console).
- Web: `src/lib/auth/session-safety.test.tsx` (warning, one sign-out, other tabs' activity, keep-alive, Stay signed in, own messages ignored, labs separate).
- Web: the same file, "closing every tab signs out" (no answer, another tab answers, another lab doesn't count, reload, stale stamp).
- Browser: `e2e/lab-session-safety.spec.ts` (copied link, all tabs, idle with reason, nothing typed survives sign-out, reopening from History, the short menu).
