import { expect, test, type Page } from "@playwright/test";

import { MANUAL, snap } from "./support/manual";
import { totp } from "./support/totp";

/**
 * The Manager's and the platform console's screens for the user manual (decision 075).
 * The front desk, bench, Chief Scientist and patient screens come from the walkthrough
 * in lab-request.spec.ts. Runs only with MANUAL=1, on the owner's own computer:
 *
 *   $env:MANUAL="1"; pnpm e2e --project=chromium lab-request manual
 */
test.skip(!MANUAL, "Set MANUAL=1 to capture the user manual's screenshots");

const STAFF_PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
const STAFF_SECRET = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"; // E2E_STAFF_TOTP_SECRET in e2e_seed.py
const ADMIN_PASSWORD = "e2e-admin-password-2026"; // fictional, from e2e_seed.py
const TEAM_SECRET = "JBSWY3DPEHPK3PXPJBSWY3DPEHPK3PXP"; // test-only, from e2e_seed.py

async function openAndSnap(page: Page, path: string, name: string) {
  await page.goto(path);
  await expect(page, `${name} opens`).toHaveURL(new RegExp(`${path}$`));
  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await snap(page, name);
}

test("the Manager's screens", async ({ browser }, testInfo) => {
  const context = await browser.newContext({ viewport: { width: 1280, height: 860 } });
  const home = await context.newPage();
  await home.goto("/l/tavnit/sign-in");
  await home
    .getByLabel("Email")
    .fill(`e2e-manual-manager-${testInfo.project.name}@tavnit-labs.example`);
  await home.getByLabel("Password", { exact: true }).fill(STAFF_PASSWORD);
  await home.getByRole("button", { name: "Sign in" }).click();
  await home.getByLabel("6-digit code").fill(totp(STAFF_SECRET));
  await home.getByRole("button", { name: "Sign in" }).click();
  await expect(home).toHaveURL(/\/l\/tavnit\/home$/);
  await snap(home, "manager-1-home");

  // A second tab, so each full page load counts as "the lab is still open" (decision 051).
  const page = await context.newPage();
  await openAndSnap(page, "/l/tavnit/catalogue", "manager-2-catalogue");
  await openAndSnap(page, "/l/tavnit/staff", "manager-3-staff");
  await openAndSnap(page, "/l/tavnit/settings", "manager-4-settings");
  await openAndSnap(page, "/l/tavnit/settings/landing", "manager-5-landing-page");
  await openAndSnap(page, "/l/tavnit/audit", "manager-6-audit-log");
  await openAndSnap(page, "/l/tavnit/statements", "manager-7-statements");
  await context.close();
});

test("the platform console", async ({ page }, testInfo) => {
  await page.setViewportSize({ width: 1280, height: 860 });
  await page.goto("/console/sign-in");
  await page.getByLabel("Email").fill(`e2e-team-${testInfo.project.name}@platform.example`);
  await page.getByLabel("Password", { exact: true }).fill(ADMIN_PASSWORD);
  await page.getByRole("button", { name: "Continue" }).click();
  await page.getByLabel("6-digit code").fill(totp(TEAM_SECRET));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/console$/);
  await snap(page, "console-1-labs");
});
