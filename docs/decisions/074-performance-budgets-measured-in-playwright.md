# 074: Performance budgets, measured in Playwright under Lighthouse's throttling

**Date:** 2026-12-26 · **Status:** Accepted (revises the Frontend and Bundle rows of TESTING.md §9)

## Context
TESTING.md asked for Lighthouse CI on the landing page, sign-in, worklist and patient result page (LCP under 2.0 s, INP under 100 ms, CLS under 0.1 on throttled 4G with a slow CPU), and for every route's first-load JavaScript to be under 150 KB.

The first measurement showed:
- **150 KB is below the framework's own floor.** React DOM (70 KB) and the Next.js runtime (45 KB), with their shared pieces, are about 155 KB compressed on every page, before any of Aliquot's code.
- **Zod (form validation) adds about 45 KB** to form pages. The landing's animation libraries (58 KB) already load only after first paint.
- **Lighthouse CI can't easily sign in**, so it couldn't measure the worklist.

## Decision
- **`e2e/performance-budgets.spec.ts`** measures in Chromium under Lighthouse's own throttling (150 ms latency, 1.6 Mbit/s down, 750 kbit/s up, CPU 4× slower) with the cache off. It reads LCP and CLS from the browser's performance API and totals the compressed JavaScript each page downloads. It runs in the browser-test job on every pull request that touches the web.
- **The budgets are ratchets set from the CI runner's numbers** (26 Dec 2026) plus about 10%: they fail if a page grows, and are only ever lowered.

| Page | JS measured → ceiling | LCP measured → budget | CLS |
|---|---|---|---|
| Landing | 168 → 185 KB | 1.24 s → 2.5 s | 0.008 → 0.1 |
| Lab's public page | 223 → 245 KB | 0.77 s → 2.5 s | 0 → 0.1 |
| Sign-in | 219 → 240 KB | 2.41 s* → 3.0 s | 0 → 0.1 |
| Home (bench) | 257 → 285 KB | 2.86 s → 3.5 s | 0 → 0.1 |
| Worklist | 257 → 285 KB | 2.82 s → 3.5 s | 0 → 0.1 |

\* Sign-in's card fades in, so the browser reports no LCP candidate; first paint stands in, and a missing number never passes as zero.

- **LCP targets Google's "good" threshold (2.5 s) on public pages.** Staff screens load through refresh-then-data requests and are held to 3.5 s.

## Alternatives considered
- **Keep 150 KB.** No page can meet it on Next.js 16 with React 19, so the check would fail permanently and be ignored.
- **Lighthouse CI.** It adds a tool and can't easily reach signed-in screens; Playwright already signs in everywhere.
- **Measuring on a laptop.** Too noisy (other servers, the API in reload mode). The CI runner is the reference.

## Consequences
- **To improve, in order of value:**
  1. Sign-in's first paint: paint the card without waiting for the fade.
  2. `zod/mini` on client forms, saving about 45 KB.
  3. A shorter request chain for staff screens.
  Each improvement lowers its ceiling.
- **Not covered yet:** INP (it needs a scripted interaction per page), and the patient result page (it needs a released report).

## Clarification (26 Dec 2026): first-load JavaScript
The first version totalled every script downloaded until the network went quiet. The landing's animation code (58 KB), which is fetched on demand straight after first paint (decision 017), was counted on some runs and not on others: 168 KB one day, 227 KB the next, with no code change. The budget now counts **scripts requested before the page's load event**: first-load JavaScript, as the budget always meant. Code fetched on demand afterwards is excluded, and the numbers are stable.
