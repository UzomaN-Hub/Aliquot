import { expect, test } from "@playwright/test";

import { totp } from "./support/totp";

/**
 * Two-step sign-in for lab staff (decision 024), on a Tavnit Labs Manager that
 * e2e_seed.py resets to "no 2FA" for each browser: set up with the QR code, save the
 * recovery codes, sign out, then get back in with the code and with a recovery code.
 */
const SIGN_IN = "/l/tavnit/sign-in";
const PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
const NEXT_STEP = 30_000; // a code from the next 30-second step (one can't be reused)

test("lab Manager: set up two-step sign-in, then sign in with a code and a recovery code", async ({
  page,
}, testInfo) => {
  const email = `e2e-manager-${testInfo.project.name}@tavnit-labs.example`;

  async function passwordStep() {
    await page.goto(SIGN_IN);
    await page.getByLabel("Email").fill(email);
    await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
    await page.getByRole("button", { name: "Sign in" }).click();
  }

  async function signOut() {
    await page.getByRole("button", { name: "Open menu" }).click();
    await page.getByRole("menuitem", { name: "Sign out" }).click();
    await expect(page).toHaveURL(/\/l\/tavnit\/sign-in$/);
  }

  // ── First sign-in: set up ───────────────────────────────────────────────
  await passwordStep();
  await expect(page.getByRole("heading", { name: "Set up two-step sign-in" })).toBeVisible();
  const qr = page.getByRole("img", { name: /QR code/ });
  await expect
    .poll(() => qr.evaluate((img: HTMLImageElement) => (img.complete ? img.naturalWidth : 0)))
    .toBeGreaterThan(0);
  const key = ((await page.getByTestId("totp-key").textContent()) ?? "").replace(/\s/g, "");

  await page.getByLabel("6-digit code").fill("000000");
  await page.getByRole("button", { name: "Turn on and continue" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText("That code didn't work.");

  await page.getByLabel("6-digit code").fill(totp(key));
  await page.getByRole("button", { name: "Turn on and continue" }).click();

  const list = page.getByRole("list", { name: "Recovery codes" });
  await expect(list.locator("li")).toHaveCount(10);
  const codes = await list.locator("li").allTextContents();
  const proceed = page.getByRole("button", { name: "Continue to Tavnit Labs" });
  await expect(proceed).toBeDisabled();
  await page.getByLabel("I've saved these codes somewhere safe").check();
  await proceed.click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);
  await expect(page.getByRole("heading", { level: 1 })).toContainText("E2E");
  await signOut();

  // ── Every time after: the code ──────────────────────────────────────────
  await passwordStep();
  await expect(page.getByRole("heading", { name: "Enter your code" })).toBeVisible();
  await page.getByLabel("6-digit code").fill(totp(key, Date.now() + NEXT_STEP));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);
  await signOut();

  // ── No phone: a recovery code, typed as from paper ──────────────────────
  await passwordStep();
  await page.getByRole("button", { name: "Use a recovery code instead" }).click();
  await page.getByLabel("Recovery code").fill(codes[0]!.toLowerCase().replace(/-/g, " "));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByText("You have 9 recovery codes left.")).toBeVisible();
  await page.getByRole("button", { name: "Continue to Tavnit Labs" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);
  await signOut();

  // A used recovery code doesn't work again.
  await passwordStep();
  await page.getByRole("button", { name: "Use a recovery code instead" }).click();
  await page.getByLabel("Recovery code").fill(codes[0]!);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("main").getByRole("alert")).toContainText(
    "That recovery code didn't work.",
  );
});
