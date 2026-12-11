import { expect, test } from "@playwright/test";

import { totp } from "./support/totp";

/**
 * Staff pages end to end (PAGES 27-28, FLOWS §11, decision 025), the way a Manager
 * would do it: invite a Lab Scientist, they join and sign in, then they leave. Their
 * open tab is sent to sign-in at once, and signing in again is refused.
 * The Manager is seeded by e2e_seed.py with 2FA on and a known secret.
 */
const PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
const SECRET = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"; // E2E_STAFF_TOTP_SECRET in e2e_seed.py
const NEW_PASSWORD = "a long first password for ngozi";

test("Manager invites a scientist, then deactivates them: out at once", async ({
  page,
  browser,
}, testInfo) => {
  const run = `${testInfo.project.name}-${Date.now().toString(36)}`;
  const email = `ngozi.${run}@tavnit-labs.example`;

  // ── The Manager signs in (password, then the code) ──────────────────────
  await page.goto("/l/tavnit/sign-in");
  await page
    .getByLabel("Email")
    .fill(`e2e-staff-manager-${testInfo.project.name}@tavnit-labs.example`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("6-digit code").fill(totp(SECRET));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);

  // ── Staff: invite a Lab Scientist in Chemical Pathology ─────────────────
  await page.getByRole("link", { name: "Staff", exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText(/\d+ (people|person)/);
  await page.getByRole("button", { name: "Invite staff" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("Full name").fill("Ngozi Okafor");
  await dialog.getByLabel("Work email").fill(email);
  await dialog.getByLabel(/Lab Scientist/).check();
  await dialog.getByLabel("Chemical Pathology").check();
  await dialog.getByRole("button", { name: "Create invite link" }).click();
  await expect(dialog.getByRole("heading", { name: "Ngozi is invited" })).toBeVisible();
  const invite = (await dialog.getByLabel("Invite link").textContent())?.trim() ?? "";
  expect(invite).toContain("/l/tavnit/set-password#token=");
  await dialog.getByRole("button", { name: "Done" }).click();

  // ── Ngozi, on her own computer, joins and signs in ──────────────────────
  const hers = await browser.newContext();
  const ngozi = await hers.newPage();
  await ngozi.goto(invite);
  await expect(ngozi.getByRole("heading", { name: "Welcome, Ngozi." })).toBeVisible();
  await ngozi.getByLabel("New password").fill(NEW_PASSWORD);
  await ngozi.getByLabel("Type it again").fill(NEW_PASSWORD);
  await ngozi.getByRole("button", { name: "Set password" }).click();
  await ngozi.getByRole("link", { name: "Go to sign-in" }).click();
  await ngozi.getByLabel("Email").fill(email);
  await ngozi.getByLabel("Password", { exact: true }).fill(NEW_PASSWORD);
  await ngozi.getByRole("button", { name: "Sign in" }).click();
  await expect(ngozi.getByRole("heading", { level: 1 })).toContainText("Ngozi");
  // A Lab Scientist has no Staff page in the bar.
  await expect(ngozi.getByRole("link", { name: "Staff", exact: true })).toHaveCount(0);

  // ── Ngozi leaves: the Manager deactivates her ───────────────────────────
  await page.reload();
  // Earlier browsers left their own "Ngozi Okafor"s: pick this run's by her email.
  await page.getByRole("row").filter({ hasText: email }).getByRole("link").click();
  await expect(page.getByRole("heading", { level: 1 })).toContainText("Ngozi Okafor");
  await expect(page.getByText(email)).toBeVisible();
  await expect(page.locator("dd").filter({ hasText: "Lab Scientist" })).toBeVisible();
  await page.getByRole("button", { name: "Deactivate Ngozi" }).click();
  await dialog.getByLabel("Reason").fill("Left the lab");
  await dialog.getByRole("button", { name: "Deactivate" }).click();
  await expect(page.getByText("Deactivated", { exact: true })).toBeVisible();

  // ── Her open tab is out at once, and she can't sign back in ─────────────
  await ngozi.reload();
  await expect(ngozi).toHaveURL(/\/l\/tavnit\/sign-in$/);
  await ngozi.getByLabel("Email").fill(email);
  await ngozi.getByLabel("Password", { exact: true }).fill(NEW_PASSWORD);
  await ngozi.getByRole("button", { name: "Sign in" }).click();
  await expect(ngozi.getByRole("main").getByRole("alert")).toContainText(
    "That email and password don't match.",
  );
  await hers.close();

  // ── The audit log has it, in plain words (PAGES 34, decision 044) ────────
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Audit log" })
    .click();
  await expect(page.getByRole("heading", { name: "Audit log" })).toBeVisible();
  await page.getByLabel("Area").selectOption("staff");
  await page.getByRole("button", { name: "Show" }).click();
  const deactivation = page.getByRole("row").filter({ hasText: "Deactivated a staff member" });
  await expect(deactivation.first()).toBeVisible();
  await deactivation.first().getByRole("button", { name: "Details" }).click();
  // Details in plain sentences, never raw data (decision 052).
  await expect(page.getByText("Reason: Left the lab").first()).toBeVisible();
  await expect(page.getByText(/"reason":/)).toHaveCount(0);

  // ── Settings (PAGES 32, decision 046): the Manager changes alert timing ──
  await page
    .getByRole("navigation", { name: "Main" })
    .getByRole("link", { name: "Settings" })
    .click();
  await expect(page.getByRole("heading", { name: "Settings", level: 1 })).toBeVisible();
  const timing = page.getByLabel("Critical alert moves on after (minutes)");
  await timing.fill("200");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText("Between 5 and 120 minutes.")).toBeVisible();
  await timing.fill("15");
  await page.getByRole("button", { name: "Save settings" }).click();
  await expect(page.getByText(/Saved\. New reports and alerts use these/)).toBeVisible();

  // ── The lab's landing page (decision 055) ──────────────────────────────
  await page.getByRole("link", { name: "Edit the landing page" }).click();
  await expect(page.getByRole("heading", { name: "Landing page", level: 1 })).toBeVisible();
  await page.getByLabel("Layout", { exact: true }).selectOption("split");
  await page.getByLabel("Statement").fill("Accurate results, on time.");
  await page.getByRole("button", { name: "Save landing page" }).click();
  await expect(page.getByText(/Saved\. Your page shows it within 5 minutes/)).toBeVisible();

  // Anyone at the lab's address sees its page, and staff go on to sign in.
  const outside = await browser.newContext();
  const visitor = await outside.newPage();
  await visitor.goto("/l/tavnit");
  await expect(visitor.getByRole("heading", { level: 1, name: "Tavnit Labs" })).toBeVisible();
  await visitor.getByRole("link", { name: "Sign in" }).click();
  await expect(visitor).toHaveURL(/\/l\/tavnit\/sign-in$/);
  await outside.close();
});
