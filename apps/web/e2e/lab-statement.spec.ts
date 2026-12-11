import { expect, test } from "@playwright/test";

import { totp } from "./support/totp";

/**
 * Lab statements (Stage 15, decision 060): the Manager makes one with their
 * authenticator code; without the right code nothing is made. (No worker runs in this
 * test, so the statement stays "being made"; the API tests cover the finished one.)
 */
const PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
const SECRET = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"; // E2E_STAFF_TOTP_SECRET in e2e_seed.py

test("the Manager makes a statement with their authenticator code", async ({ page }, testInfo) => {
  await page.goto("/l/tavnit/sign-in");
  await page
    .getByLabel("Email")
    .fill(`e2e-statement-manager-${testInfo.project.name}@tavnit-labs.example`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("6-digit code").fill(totp(SECRET));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);

  await page.getByRole("link", { name: "lab statements" }).click();
  await expect(page.getByRole("heading", { name: "Lab statements", level: 1 })).toBeVisible();
  const form = page.getByRole("form", { name: "Make a statement" });

  await form.getByLabel("Authenticator code").fill("000000");
  await form.getByRole("button", { name: "Make the statement" }).click();
  await expect(form.getByText(/That code didn't work/)).toBeVisible();

  // A code works once: sign-in used this step's, so use the next one (allowed drift).
  await form.getByLabel("Authenticator code").fill(totp(SECRET, Date.now() + 30_000));
  await form.getByRole("button", { name: "Make the statement" }).click();
  await expect(page.getByText("Asked. It appears below when it's ready.")).toBeVisible();
  await expect(page.getByText("Being made…").first()).toBeVisible();
});
