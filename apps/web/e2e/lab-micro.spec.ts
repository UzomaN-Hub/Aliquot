import { expect, test, type Browser } from "@playwright/test";

import { totp } from "./support/totp";

/**
 * Microbiology, day one and day two (Stages 12 and 13, decisions 056 to 058): Front
 * Desk requests a urine M/C/S; the Microbiology scientist receives it, records
 * macroscopy, microscopy and the Gram stain (version 1); the next day reads the plates,
 * identifies E. coli, fills the urine panel and reads every antibiotic (version 2),
 * then sends it for verification.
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
  // The lab's organisms and antibiotics (decision 056), if not loaded yet.
  await manager.getByRole("link", { name: "← Catalogue" }).click();
  await manager.getByRole("link", { name: "Organisms and antibiotics" }).click();
  const loadLists = manager.getByRole("button", { name: "Load the default lists" });
  const ecoli = manager.getByRole("cell", { name: "Escherichia coli", exact: true });
  await expect(loadLists.or(ecoli)).toBeVisible();
  if (await loadLists.isVisible()) await loadLists.click();
  await expect(ecoli).toBeVisible();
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

  // ── Day two: the plates are read, E. coli identified, sensitivities read ─
  await work.getByLabel("Culture result").selectOption("growth");
  await work.getByLabel("Incubated (hours)").fill("24");
  await work.getByRole("button", { name: "Add an organism" }).click();
  const organism = work.getByRole("region", { name: "Organism 1" });
  // The section is labelled "Organism 1" too: pick the dropdown itself.
  await organism
    .getByRole("combobox", { name: "Organism 1", exact: true })
    .selectOption({ label: "Escherichia coli" });
  await organism.getByLabel("Colony count 1").fill(">10^5 CFU/mL");
  await organism.getByLabel("Antibiotic panel 1").selectOption({ label: "Urine, Gram-negative" });
  await organism.getByRole("button", { name: "Use this panel" }).click();
  const results = organism.getByLabel(/ result$/);
  await expect(results).toHaveCount(10);
  for (const select of await results.all()) await select.selectOption("S");
  await organism.getByLabel("Ciprofloxacin result").selectOption("R");
  await work.getByRole("button", { name: "Save work" }).click();
  await expect(scientist.getByText("Saved as version 2.")).toBeVisible();
  await expect(work.getByLabel("Pus cells")).toHaveValue("20-25 /HPF"); // day one kept
  await scientist.getByRole("button", { name: "Send for verification" }).click();
  await expect(scientist.getByText(/Sent for verification/)).toBeVisible();

  // ── The Chief Scientist verifies and releases (Stage 14, decision 059) ──
  // Another person, so the shared test secret's current code is theirs to use once too.
  const office2 = await signIn(browser, `e2e-micro-chief-${project}@tavnit-labs.example`, true);
  const chief = office2.page;
  await chief.getByRole("link", { name: "Verification", exact: true }).click();
  await chief.getByRole("link", { name: `Review ${number}-MB1` }).click();
  await expect(chief).toHaveURL(/\/micro$/);
  const panel = chief.getByRole("region", { name: "Chief Scientist" });
  await panel.getByRole("button", { name: "Verify and release" }).click();
  await expect(chief.getByText(/^Released by E2E Micro Chief/)).toBeVisible();
  // No worker runs in this test, so the PDF shows as on its way.
  await expect(chief.getByRole("region", { name: "Reports" })).toBeVisible();
});
