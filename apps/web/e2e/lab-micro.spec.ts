import { expect, test, type Browser } from "@playwright/test";

import { totp } from "./support/totp";

/**
 * Microbiology, day one and day two (Stage 12, decisions 056 and 057): Front Desk
 * requests a urine M/C/S; the Microbiology scientist receives it, records macroscopy,
 * microscopy and the Gram stain, saves (version 1), then reads the plates the next day
 * (version 2) and sends it for verification.
 */
const PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
const SECRET = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"; // E2E_STAFF_TOTP_SECRET in e2e_seed.py
const DESK = "blessing@tavnit-labs.example";

async function signIn(browser: Browser, email: string, twoStep = false) {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto("/l/tavnit/sign-in");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  if (twoStep) {
    await page.getByLabel("6-digit code").fill(totp(SECRET));
    await page.getByRole("button", { name: "Sign in" }).click();
  }
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);
  return { context, page };
}

test("Microbiology: urine M/C/S over two days, then off to verification", async ({
  browser,
}, testInfo) => {
  const project = testInfo.project.name;
  const run = `${project.slice(0, 2)}${Date.now().toString(36).slice(-5)}`;

  // ── The Manager prices the test (the defaults include it) ───────────────
  const office = await signIn(browser, `e2e-micro-manager-${project}@tavnit-labs.example`, true);
  const manager = office.page;
  await manager.getByRole("link", { name: "Catalogue", exact: true }).click();
  const copy = manager.getByRole("button", { name: "Copy the default tests" });
  const umcs = manager.getByRole("link", { name: /Urine microscopy, culture/ });
  await expect(copy.or(umcs)).toBeVisible();
  if (await copy.isVisible()) await copy.click();
  await umcs.click();
  await manager.getByLabel("Price (₦)").fill("5000");
  await manager.getByRole("button", { name: "Save changes" }).click();
  await expect(manager.getByText("Saved.")).toBeVisible();
  await office.context.close();

  // ── Front desk: patient, request, payment, collection ───────────────────
  const { page } = await signIn(browser, DESK);
  await page.getByRole("link", { name: "Patients", exact: true }).click();
  await page.getByRole("link", { name: "Register a patient" }).click();
  await page.getByLabel("Surname").fill("Ade");
  await page.getByLabel("Other names").fill(`Bola${run}`);
  await page.getByLabel("Sex").selectOption("F");
  await page.getByLabel("Date of birth").fill("1990-01-01");
  await page.getByRole("button", { name: "Register patient" }).click();
  await page.getByRole("link", { name: "New request" }).click();
  await page.getByLabel(/Urine microscopy, culture/).check();
  await page.getByRole("button", { name: "Create request" }).click();
  const labNo = page.getByRole("heading", { level: 1 });
  await expect(labNo).toHaveText(/^\d{6}-\d{4}$/);
  const number = (await labNo.textContent()) ?? "";
  await page.getByLabel("Paid by").selectOption("cash");
  await page.getByRole("button", { name: "Record payment of ₦5,000" }).click();
  const pot = page.getByRole("listitem", { name: `Container ${number}-MB1` });
  await expect(pot).toContainText("Urine (midstream)");
  await pot.getByRole("button", { name: "Mark collected" }).click();
  await expect(pot.getByText(/^Collected /)).toBeVisible();

  // ── Day one at the microbiology bench ───────────────────────────────────
  const bench = await signIn(browser, `e2e-micro-${project}@tavnit-labs.example`);
  const scientist = bench.page;
  await scientist.getByRole("link", { name: "Reception", exact: true }).click();
  await scientist.getByLabel("Barcode").fill(`${number}-MB1`);
  await scientist.getByLabel("Barcode").press("Enter");
  await scientist.getByRole("button", { name: "Receive sample" }).click();
  await expect(scientist.getByText(new RegExp(`^Received ${number}-MB1, due`))).toBeVisible();
  await scientist.getByRole("link", { name: "Worklist", exact: true }).click();
  await scientist.getByRole("link", { name: `Enter results for ${number}-MB1` }).click();
  await expect(scientist).toHaveURL(/\/micro$/); // the workbench, not the value grid

  const work = scientist.getByRole("form", { name: /Urine microscopy, culture/ });
  await work.getByLabel("Appearance").fill("Turbid");
  await work.getByLabel("Pus cells").fill("20-25 /HPF");
  await work.getByRole("button", { name: "Add what the Gram stain shows" }).click();
  await work.getByLabel("Amount 1").selectOption("many");
  await work.getByLabel("CLED agar").check();
  await work.getByRole("button", { name: "Save work" }).click();
  await expect(scientist.getByText("Saved as version 1.")).toBeVisible();
  await expect(scientist.getByRole("button", { name: "Send for verification" })).toBeDisabled();

  // ── Day two: the plates are read ────────────────────────────────────────
  await work.getByLabel("Culture result").selectOption("growth");
  await work.getByLabel("Incubated (hours)").fill("24");
  await work.getByRole("button", { name: "Save work" }).click();
  await expect(scientist.getByText("Saved as version 2.")).toBeVisible();
  await expect(work.getByLabel("Pus cells")).toHaveValue("20-25 /HPF"); // day one kept
  await scientist.getByRole("button", { name: "Send for verification" }).click();
  await expect(scientist.getByText(/Sent for verification/)).toBeVisible();
});
