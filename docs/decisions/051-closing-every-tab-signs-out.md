# 051: Closing every tab signs out, and leaving the app leaves nothing in memory

**Date:** 2026-12-09 · **Status:** Accepted

## Context
Uzoma's first full test found two holes in sign-in safety (decision 030):

1. **Reopening from History.** He closed the lab's tab, opened it again from the browser's History, and was still signed in. The refresh cookie is a browser-session cookie: it lasts until the whole *browser* closes. On a shared lab computer people close the tab, not the browser.
2. **A pre-filled sign-in form.** After signing out, the email and password he had typed were back in the form, without a password manager. The cause was our app, not the browser. With Cache Components, Next.js 16 keeps pages you visited alive in memory (React's `<Activity>`), together with what was typed in them, so going back is instant. Sign-out moved to the sign-in page *inside the same page memory*, so the old form came back as it was. The same memory also kept the 2FA code and, after first sign-in, the recovery codes.

## Decision
- **Leaving the app is always a full page load** (`window.location.replace`): sign-out, idle sign-out, "signed out in another tab", lab and console. A full load throws away all of the page's memory: kept pages, cached patient data, the access token.
- **Once signed in, the sign-in form is unmounted** (an "Opening…" step), so no password, code or recovery code stays in a kept page. Coming back to the sign-in page later starts clean.
- **Closing every tab signs out** (`apps/web/src/lib/auth/open-tabs.ts`). A page that loads with no session in memory first asks: *is this lab still open?*
  - This tab reloading counts: on the way out (`pagehide`) the tab stamps the time in `sessionStorage`, which belongs to that tab. A stamp under 10 seconds old means a reload or a full page load inside the app.
  - Another open, signed-in tab of the same lab counts: it answers over a `BroadcastChannel` within 400 ms.
  - Otherwise the page **ends the session on the server** (sign-out with the cookie, which revokes the refresh token) and shows sign-in. The cookie left in the browser then opens nothing, even when called from the dev tools.
  - No message is shown. The page can't tell "you closed every tab" from "this browser never signed in" (a copied link), and a wrong message is worse than none.
- **The top-right menu is short:** who you are, the theme, Sign out (and *My account* in the console). The pages are already in the top bar. On narrower screens (under 1024 px), where the top bar has no room for them, the menu lists the pages too. The top bar now switches at 1024 px instead of 768 px, because the Manager and Chief Scientists have 7 links.

## Alternatives considered
- **A short refresh-cookie lifetime (minutes).** It would also end sessions while people work in an open tab. The 15-minute idle limit already covers abandoned sessions.
- **Sign out on `pagehide` of the last tab.** A closing tab can't know it's the last one, and requests sent while a page closes are often dropped. Asking when a page *opens* is reliable.
- **One tab only, with no new tabs.** Labs open a patient in a second tab all the time.
- **Turning Cache Components off.** It would lose instant back/forward and prefetching (FRONTEND.md performance). The full-page exit fixes the leak at its source.

## Consequences
- Close every tab, wait 10 seconds, and reopening asks for sign-in. Reopening a closed tab within those 10 seconds (Ctrl+Shift+T straight away) still restores it, the same as an accidental reload.
- Leaving the app *in the same tab* (for another website) and coming back more than 10 seconds later also asks for sign-in: the lab wasn't open anywhere in between. Links that leave the app should open in a new tab.
- A browser that freezes a long-hidden tab might not answer the question. The worst case is one extra sign-in, never a session left open.
- Anyone at a computer where the lab is *open* can still use it: the 15-minute idle sign-out and locking the screen (Windows key + L) cover that.
- Tests: `src/lib/auth/session-safety.test.tsx` ("closing every tab signs out") and `e2e/lab-session-safety.spec.ts` (nothing typed survives sign-out, reopening from History, the short menu).
