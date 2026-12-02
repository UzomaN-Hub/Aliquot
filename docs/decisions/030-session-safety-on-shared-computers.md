# 030 — Sessions for shared lab computers: 15 idle minutes, browser close, all tabs

**Date:** 2026-12-02 · **Status:** Accepted (replaces the 8-hour idle rule in decision 013)

## Context
Uzoma tested staging. He signed in, pasted the address into a new tab and was already signed in, then asked whether that was a flaw. It isn't: the session belongs to the browser, and the address carries no secret. But it raised the real issue. Front desk and bench computers are **shared**, and the rules were too loose for that:
- the idle limit was **8 hours**;
- the refresh cookie **survived closing the browser** (7 days);
- ARCHITECTURE §9 described "sign out in one tab signs out every tab", but it **had never been built**. Other tabs kept showing the page until their next request.

## Decision
- **15 idle minutes end a session** (`SESSION_IDLE_MINUTES = 15`, lab and console).
  - **Server:** every signed-in request checks `last_used_at` (decision 025's per-request check). Past the limit, the whole device session is revoked, so the refresh cookie can't revive it. Activity is recorded at most once a minute.
  - **Browser:** a shared activity clock (a timestamp in `localStorage`, no data) counts input in any tab of that lab.
    - At 14 quiet minutes a pinned warning offers **Stay signed in**.
    - At 15, every tab signs out.
  - While someone is typing without saving, the browser pings the server every few minutes, so the server never thinks they're idle.
- **Closing the browser signs out:** refresh cookies are browser-session cookies (no Max-Age/Expires). The server's 7-day cap still applies.
- **All tabs in step:** a `BroadcastChannel` per lab (`aliquot-auth:lab:<slug>`, and `…:console`), with a `storage`-event fallback.
  - Signing out, timing out, or the server ending the session in one tab sends every other tab to sign-in.
  - Signing in as someone else reloads tabs still showing the previous person.
  - Each message carries the sending tab's id, because a tab hears its own broadcasts.
- **One redirect, with the reason:** the session store records why it ended (`user`, `idle`, `elsewhere`, `ended`), and only the SessionGate redirects. Two redirects used to race; in one test the gate's refresh won and put the person back on the home page.
- **Sign-in says why:** "signed out after 15 minutes without activity", "signed out in another tab", or "your session has ended".

## Alternatives considered
- **Keep 8 hours:** too long for a shared screen showing patient data. Uzoma rejected it.
- **Server-only idle:** the screen would keep showing data until the next click.
- **Client-only idle:** a stolen token could keep working; the server must enforce it too.
- **Per-tab idle timers:** working in one tab would sign you out of the others.

## Consequences
- Staff re-enter their password (and 2FA code) after 15 quiet minutes or a browser restart. That's the price of shared computers.
- Unsaved work across an idle sign-out (FLOWS §10, "kept through re-sign-in") is built with result entry, the first long form.
- Later, per-lab settings may only make these rules **stricter** (for example 10 minutes); never looser without a decision.
