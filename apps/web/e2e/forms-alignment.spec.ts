import { expect, test, type Page } from "@playwright/test";

import { totp } from "./support/totp";

/**
 * Side-by-side fields line up (decision 071; Uzoma raised it twice). On every form a
 * Manager can open, any two controls sharing a line must start at the same height,
 * whatever their labels, hints or errors. A new form that skips FieldRow fails here.
 */
const PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
const SECRET = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"; // E2E_STAFF_TOTP_SECRET in e2e_seed.py

const main = (page: Page) => page.getByRole("navigation", { name: "Main" });

// Each form, reached the way a person reaches it: links inside the app, in one tab.
// (Full page loads in a second tab relied on the first tab's "still open" heartbeat,
// which WebKit throttles in the background; decision 051.)
const FORMS: [string, string, (page: Page) => Promise<void>][] = [
  [
    "Lab settings",
    "/l/tavnit/settings",
    (p) => main(p).getByRole("link", { name: "Settings" }).click(),
  ],
  [
    "Landing page",
    "/l/tavnit/settings/landing",
    (p) => p.getByRole("link", { name: "Edit the landing page" }).click(),
  ],
  [
    "Lab statements",
    "/l/tavnit/statements",
    async (p) => {
      await main(p).getByRole("link", { name: "Home" }).click();
      await p.getByRole("link", { name: "lab statements" }).click();
    },
  ],
  [
    "New test",
    "/l/tavnit/catalogue/new",
    async (p) => {
      await main(p).getByRole("link", { name: "Catalogue" }).click();
      await p
        .getByRole("link", { name: /^(Add a test|Or add your own test)$/ })
        .first()
        .click();
    },
  ],
  ["Audit log", "/l/tavnit/audit", (p) => main(p).getByRole("link", { name: "Audit log" }).click()],
];

type Misaligned = { first: string; second: string; difference: number };

/** Pairs of visible controls side by side on one line whose tops differ. */
function misaligned(page: Page): Promise<Misaligned[]> {
  return page.evaluate(() => {
    const controls = [
      ...document.querySelectorAll<HTMLElement>(
        "input:not([type=hidden]):not([type=checkbox]):not([type=radio]), select, textarea",
      ),
    ]
      .map((element) => {
        const box = element.getBoundingClientRect();
        const label =
          (element as HTMLInputElement).labels?.[0]?.textContent?.trim() ||
          element.getAttribute("aria-label") ||
          element.getAttribute("name") ||
          element.tagName.toLowerCase();
        return { box, label };
      })
      .filter(({ box }) => box.width > 0 && box.height > 0);

    const found: { first: string; second: string; difference: number }[] = [];
    controls.forEach((a, i) => {
      controls.slice(i + 1).forEach((b) => {
        const sideBySide = a.box.right <= b.box.left || b.box.right <= a.box.left;
        const sameLine = a.box.top < b.box.bottom && b.box.top < a.box.bottom;
        const difference = Math.abs(a.box.top - b.box.top);
        if (sideBySide && sameLine && difference > 1) {
          found.push({ first: a.label, second: b.label, difference: Math.round(difference) });
        }
      });
    });
    return found;
  });
}

test("side-by-side fields line up on every form", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1280, height: 900 }); // wide: fields sit in rows
  await page.goto("/l/tavnit/sign-in");
  await page
    .getByLabel("Email")
    .fill(`e2e-forms-manager-${testInfo.project.name}@tavnit-labs.example`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("6-digit code").fill(totp(SECRET));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);

  for (const [name, path, open] of FORMS) {
    await open(page);
    await expect(page, `${name} opens`).toHaveURL(new RegExp(`${path}$`));
    await expect(page.getByRole("heading", { level: 1 }), name).toBeVisible();
    await page.waitForLoadState("networkidle");
    const controls = page.locator("input:not([type=hidden]), select, textarea");
    expect(await controls.count(), `${name} has fields to measure`).toBeGreaterThan(0);
    expect(await misaligned(page), `${name}: fields on one line must line up`).toEqual([]);
  }
});
