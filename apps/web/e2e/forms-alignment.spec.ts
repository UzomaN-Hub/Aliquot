import { expect, test, type Page } from "@playwright/test";

import { totp } from "./support/totp";

/**
 * Side-by-side fields line up (decision 071; Uzoma raised it twice). On every form a
 * Manager can open, any two controls sharing a line must start at the same height,
 * whatever their labels, hints or errors. A new form that skips FieldRow fails here.
 */
const PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
const SECRET = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"; // E2E_STAFF_TOTP_SECRET in e2e_seed.py

const FORMS = [
  ["Lab settings", "/l/tavnit/settings"],
  ["Landing page", "/l/tavnit/settings/landing"],
  ["Lab statements", "/l/tavnit/statements"],
  ["New test", "/l/tavnit/catalogue/new"],
  ["Register a patient", "/l/tavnit/patients/new"],
  ["Staff", "/l/tavnit/staff"],
  ["Audit log", "/l/tavnit/audit"],
] as const;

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

  for (const [name, path] of FORMS) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 }), name).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect(await misaligned(page), `${name}: fields on one line must line up`).toEqual([]);
  }
});
