import { expect, test, type Page } from "@playwright/test";

/**
 * Performance budgets (TESTING.md §9, decision 074), measured the way Lighthouse does:
 * slow 4G (150 ms latency, 1.6 Mbit/s down, 750 kbit/s up) and a CPU slowed 4×, with
 * the browser's cache off so each page pays its full first-load cost.
 *
 * Per page (decision 074):
 * - First-load JavaScript (compressed; requested before the load event) under the
 *   page's ceiling. React DOM (70 KB)
 *   and the Next.js runtime (45 KB) alone are ~155 KB with their shared pieces, so
 *   each ceiling is today's size plus ~10%: a ratchet that fails if a page grows and
 *   is only ever lowered;
 * - Largest Contentful Paint (LCP) within Google's "good" 2.5 s on public pages (sign-in
 *   3 s, see below); staff screens load through refresh-then-data requests: 3.5 s;
 * - Cumulative Layout Shift (CLS) under 0.1 everywhere.
 *
 * Chromium only: it is the browser that exposes throttling and these timings.
 */
const PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
type Budget = { jsKb: number; lcpMs: number; cls: number };
const CLS = 0.1;

const PUBLIC_PAGES: [string, string, Budget][] = [
  // Ceilings: the CI runner's measurement (26 Dec 2026) plus ~10% (decision 074).
  ["Landing", "/", { jsKb: 185, lcpMs: 2500, cls: CLS }],
  ["Lab's public page", "/l/tavnit", { jsKb: 245, lcpMs: 2500, cls: CLS }],
  // Its card fades in, so first paint stands in for LCP: 2.4 s today, to bring down.
  ["Sign-in", "/l/tavnit/sign-in", { jsKb: 240, lcpMs: 3000, cls: CLS }],
];
const STAFF_PAGES: [string, string, Budget][] = [
  ["Home (bench)", "/l/tavnit/home", { jsKb: 285, lcpMs: 3500, cls: CLS }],
  ["Worklist", "/l/tavnit/worklist", { jsKb: 285, lcpMs: 3500, cls: CLS }],
];

type Measured = { name: string; jsKb: number; lcpMs: number; cls: number; budget: Budget };

async function measure(page: Page, name: string, path: string, budget: Budget): Promise<Measured> {
  const cdp = await page.context().newCDPSession(page);
  await cdp.send("Network.enable");
  await cdp.send("Network.setCacheDisabled", { cacheDisabled: true });
  await cdp.send("Network.emulateNetworkConditions", {
    offline: false,
    latency: 150,
    downloadThroughput: (1.6 * 1024 * 1024) / 8,
    uploadThroughput: (750 * 1024) / 8,
  });
  await cdp.send("Emulation.setCPUThrottlingRate", { rate: 4 });

  // First-load JavaScript: scripts the page asks for before its load event. Code
  // fetched on demand afterwards (the landing's animation, decision 017) is left out;
  // counting it made the number depend on timing (decision 074).
  const firstLoad: import("@playwright/test").Request[] = [];
  let loaded = false;
  const onRequest = (request: import("@playwright/test").Request) => {
    if (!loaded && request.resourceType() === "script") firstLoad.push(request);
  };
  page.on("request", onRequest);
  await page.goto(path, { waitUntil: "load" });
  loaded = true;
  page.off("request", onRequest);
  await expect(page, `${name} stays on its own address`).toHaveURL(new RegExp(`${path}$`));
  await page.waitForLoadState("networkidle");
  const sizes = firstLoad.map(async (request) => {
    await request.response();
    return (await request.sizes()).responseBodySize; // compressed bytes
  });

  const { lcpMs, cls } = await page.evaluate(
    () =>
      new Promise<{ lcpMs: number; cls: number }>((resolve) => {
        let lcpMs = 0;
        let cls = 0;
        new PerformanceObserver((list) => {
          for (const entry of list.getEntries()) lcpMs = entry.startTime;
        }).observe({ type: "largest-contentful-paint", buffered: true });
        new PerformanceObserver((list) => {
          for (const entry of list.getEntries() as (PerformanceEntry & {
            value: number;
            hadRecentInput: boolean;
          })[]) {
            if (!entry.hadRecentInput) cls += entry.value;
          }
        }).observe({ type: "layout-shift", buffered: true });
        setTimeout(() => {
          // A page whose content fades in may report no LCP candidate at all; then the
          // first paint of any content stands in, so a missing number never passes as 0.
          if (lcpMs === 0) {
            const fcp = performance.getEntriesByName("first-contentful-paint")[0];
            lcpMs = fcp ? fcp.startTime : Number.POSITIVE_INFINITY;
          }
          resolve({ lcpMs, cls });
        }, 1000);
      }),
  );
  const jsKb = (await Promise.all(sizes)).reduce((a, b) => a + b, 0) / 1024;
  await cdp.detach();
  return {
    name,
    jsKb: Math.round(jsKb),
    lcpMs: Math.round(lcpMs),
    cls: Number(cls.toFixed(3)),
    budget,
  };
}

function overBudget(m: Measured): string[] {
  const over = [];
  const b = m.budget;
  if (m.jsKb >= b.jsKb) over.push(`JS ${m.jsKb} KB (budget ${b.jsKb})`);
  if (m.lcpMs >= b.lcpMs) over.push(`LCP ${m.lcpMs} ms (budget ${b.lcpMs})`);
  if (m.cls >= b.cls) over.push(`CLS ${m.cls} (budget ${b.cls})`);
  return over;
}

test.describe("performance budgets (Chromium)", () => {
  test.skip(({ browserName }) => browserName !== "chromium", "throttling is Chromium-only");
  test.setTimeout(180_000);

  test("public pages and staff screens stay within budget", async ({ browser }) => {
    const results: Measured[] = [];

    // Public pages: a fresh browser each, like a first visit.
    for (const [name, path, budget] of PUBLIC_PAGES) {
      const context = await browser.newContext();
      results.push(await measure(await context.newPage(), name, path, budget));
      await context.close();
    }

    // Staff screens: signed in, with a second tab measured while the first stays
    // open (a fresh load with no tab open asks to sign in again, decision 051).
    const context = await browser.newContext();
    const home = await context.newPage();
    await home.goto("/l/tavnit/sign-in");
    await home.getByLabel("Email").fill("chidinma@tavnit-labs.example");
    await home.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await home.getByRole("button", { name: "Sign in" }).click();
    await expect(home).toHaveURL(/\/l\/tavnit\/home$/);
    for (const [name, path, budget] of STAFF_PAGES) {
      results.push(await measure(await context.newPage(), name, path, budget));
    }
    await context.close();

    console.log(
      ["| Page | JS (KB) | LCP (ms) | CLS |", "|---|---|---|---|"]
        .concat(results.map((m) => `| ${m.name} | ${m.jsKb} | ${m.lcpMs} | ${m.cls} |`))
        .join("\n"),
    );
    const failures = results.flatMap((m) => overBudget(m).map((o) => `${m.name}: ${o}`));
    expect(failures, "over budget").toEqual([]);
  });
});
