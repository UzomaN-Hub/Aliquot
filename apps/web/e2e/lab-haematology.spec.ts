import { expect, test, type Browser } from "@playwright/test";

import { totp } from "./support/totp";

/**
 * Haematology end to end (Stage 11, decision 047): Front Desk requests an FBC and a
 * genotype, the Haematology scientist receives the EDTA tube and enters the FBC. The
 * differential total shows as it's typed and a wrong one is caught before saving; the
 * absolute counts fill in by themselves; the genotype is picked from its list.
 */
const PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
const SECRET = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"; // E2E_STAFF_TOTP_SECRET in e2e_seed.py
const DESK = "blessing@tavnit-labs.example";
const SCIENTIST = "musa@tavnit-labs.example"; // Haematology, from dev_db.py

async function priceTests(browser: Browser, project: string) {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto("/l/tavnit/sign-in");
  await page.getByLabel("Email").fill(`e2e-haem-manager-${project}@tavnit-labs.example`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("6-digit code").fill(totp(SECRET));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);
  for (const name of [/Full blood count/, /Haemoglobin genotype/]) {
    await page.getByRole("link", { name: "Catalogue", exact: true }).click();
    const copy = page.getByRole("button", { name: "Copy the default tests" });
    const test = page.getByRole("link", { name });
    await expect(copy.or(test)).toBeVisible();
    if (await copy.isVisible()) await copy.click();
    await test.click();
    await page.getByLabel("Price (₦)").fill("2500");
    await page.getByRole("button", { name: "Save changes" }).click();
    await expect(page.getByText("Saved.")).toBeVisible();
  }
  await context.close();
}

async function signIn(browser: Browser, email: string) {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto("/l/tavnit/sign-in");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);
  return { context, page };
}

test("Haematology: FBC with differential, absolute counts and a genotype", async ({
  browser,
}, testInfo) => {
  await priceTests(browser, testInfo.project.name);
  const run = `${testInfo.project.name.slice(0, 2)}${Date.now().toString(36).slice(-5)}`;

  // ── Front desk: patient, request, payment, collection ───────────────────
  const { page } = await signIn(browser, DESK);
  await page.getByRole("link", { name: "Patients", exact: true }).click();
  await page.getByRole("link", { name: "Register a patient" }).click();
  await page.getByLabel("Surname").fill("Bello");
  await page.getByLabel("Other names").fill(`Amina${run}`);
  await page.getByLabel("Sex").selectOption("F");
  await page.getByLabel("Date of birth").fill("1990-05-01");
  await page.getByRole("button", { name: "Register patient" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(`BELLO, Amina${run}`);

  await page.getByRole("link", { name: "New request" }).click();
  await page.getByLabel(/Full blood count/).check();
  await page.getByLabel(/Haemoglobin genotype/).check();
  await expect(page.getByText("2 tests · ₦5,000")).toBeVisible();
  await page.getByRole("button", { name: "Create request" }).click();
  const labNo = page.getByRole("heading", { level: 1 });
  await expect(labNo).toHaveText(/^\d{6}-\d{4}$/);
  const number = (await labNo.textContent()) ?? "";
  await page.getByLabel("Paid by").selectOption("cash");
  await page.getByRole("button", { name: "Record payment of ₦5,000" }).click();
  // Both tests share one EDTA tube.
  const tube = page.getByRole("listitem", { name: `Container ${number}-HM1` });
  await expect(tube).toContainText("EDTA whole blood");
  await tube.getByRole("button", { name: "Mark collected" }).click();
  await expect(tube.getByText(/^Collected /)).toBeVisible();

  // ── The haematology bench: receive, then enter ──────────────────────────
  const bench = await signIn(browser, SCIENTIST);
  const scientist = bench.page;
  await scientist.getByRole("link", { name: "Reception", exact: true }).click();
  await scientist.getByLabel("Barcode").fill(`${number}-HM1`);
  await scientist.getByLabel("Barcode").press("Enter");
  await scientist.getByRole("button", { name: "Receive sample" }).click();
  await expect(scientist.getByText(new RegExp(`^Received ${number}-HM1, due`))).toBeVisible();
  await scientist.getByRole("link", { name: "Worklist", exact: true }).click();
  await scientist.getByRole("link", { name: `Enter results for ${number}-HM1` }).click();

  const values: [string, string][] = [
    ["White cells (WBC)", "8.2"],
    ["Red cells (RBC)", "4.10"],
    ["Haemoglobin (Hb)", "11.0"],
    ["Haematocrit (PCV)", "34.0"],
    ["MCV", "83"],
    ["MCH", "26.8"],
    ["MCHC", "32.4"],
    ["RDW-CV", "13.0"],
    ["Platelets", "312"],
    ["Neutrophils", "62.0"],
    ["Lymphocytes", "30.0"],
    ["Monocytes", "5.0"],
    ["Eosinophils", "2.5"],
    ["Basophils", "3.0"], // a slip: the total becomes 102.5%
  ];
  for (const [name, value] of values) {
    await scientist.getByLabel(`${name} result`, { exact: true }).fill(value);
  }
  await expect(scientist.getByText(/Differential total: 102\.5%/)).toBeVisible();
  await scientist.getByLabel("Basophils result", { exact: true }).fill("0.5");
  await expect(scientist.getByText(/Differential total: 100\.0%/)).toBeVisible();

  // The absolute neutrophil count fills in by itself: 8.2 × 62% = 5.08.
  const absolute = scientist.getByRole("row").filter({ hasText: "Neutrophils (absolute)" });
  await expect(absolute).toContainText("5.08");
  await scientist.getByLabel("Genotype result").selectOption("AS");
  await scientist.getByRole("button", { name: "Save results" }).click();
  await expect(scientist.getByText(/All results are in/)).toBeVisible();
  await bench.context.close();
});
