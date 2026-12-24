# 070: Five idle minutes, and the time checked first when a tab comes back

**Date:** 2026-12-20 · **Status:** Accepted (replaces the 15 minutes of decision 030)

## Context
Two findings from Uzoma's test on staging:
1. **15 minutes is too long.** A scientist called away to a patient leaves a signed-in screen that anyone can use or read.
2. **A tab left quiet stayed signed in on return.** The browser's idle clock ticks once a second, but background tabs are slowed down and a sleeping laptop stops them entirely. On return, the first mouse movement counted as "activity" *before* the clock checked the time, so the old page stayed on screen.

The server was safe throughout: any request after the limit ends the session, so the data stayed protected. But what was already on screen stayed readable until the next click.

A third, related weakness: signing out waited for the server before clearing the screen. A free-tier server can take about 30 s to wake.

## Decision
- **5 minutes**, in the browser and on the server (`session_idle_minutes`, `IDLE_LIMIT_MS`), with the warning at 4. While someone is active, the browser tells the server every 2 minutes (was 4), well inside the limit.
- **Check the time first.** On every activity event, and whenever a tab becomes visible, gains focus or is restored, a quiet spell past the limit signs out first; that movement doesn't count.
- **The screen first, then the server.** Signing out clears the session in this tab and every other tab at once, then tells the server (the console waits at most 3 s before showing sign-in). If the server never hears, its own 5-minute rule ends the session.
- The sign-in page's message is built from the constant, so it can't drift from the limit.

## Alternatives considered
- **Keep 15 minutes.** Too long for shared computers in a busy lab.
- **2–3 minutes.** Reading a long report or waiting at an analyser would sign people out constantly. Five minutes, with a warning and "Stay signed in", is the balance.
- **A per-lab setting.** Possible later; one safe default first.

## Consequences
- Staff away for more than 5 minutes sign in again (Managers and Chief Scientists with their authenticator).
- The legal documents (terms, DPA, acceptable use, security policy, cookie notice) now say 5 minutes.
- Tests:
  - **unit:** the warning at 4 and sign-out at 5; coming back late signs out, and that movement isn't counted; showing the tab checks at once; coming back in time carries on;
  - **API:** 6 quiet minutes end a lab or console session, refresh included; 4 minutes keep it;
  - **browser:** 6 quiet minutes sign out with the message; moving the mouse on return to a quiet tab still signs out.
