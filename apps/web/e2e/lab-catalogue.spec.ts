import { expect, test } from "@playwright/test";

import { totp } from "./support/totp";

/**
 * Test catalogue end to end (PAGES 29-30, decision 028): the Manager copies the
 * defaults in (first browser only; it's safe to repeat), prices FBS, and sets
 * potassium to an adult row plus a children's row. Every run ends in the same state.
 */
const PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
const SECRET = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"; // E2E_STAFF_TOTP_SECRET in e2e_seed.py

test("Manager sets up the catalogue: defaults, a price, a children's range", async ({
  page,
}, testInfo) => {
  const naira = String(1000 + Math.floor(Math.random() * 8999));

  await page.goto("/l/tavnit/sign-in");
  await page
    .getByLabel("Email")
    .fill(`e2e-catalogue-manager-${testInfo.project.name}@tavnit-labs.example`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("6-digit code").fill(totp(SECRET));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);

  // ── The catalogue: copy the defaults in if this lab has none yet ────────
  await page.getByRole("link", { name: "Catalogue", exact: true }).click();
  const copy = page.getByRole("button", { name: "Copy the default tests" });
  const eucr = page.getByRole("link", { name: /E\/U\/Cr/ });
  await expect(copy.or(eucr)).toBeVisible();
  if (await copy.isVisible()) await copy.click();
  await expect(eucr).toBeVisible();

  // ── Price FBS ───────────────────────────────────────────────────────────
  await page.getByRole("link", { name: /Fasting blood sugar/ }).click();
  await page.getByLabel("Price (₦)").fill(naira);
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await page.getByRole("link", { name: "← Catalogue" }).click();
  const fbsRow = page.getByRole("row", { name: /Fasting blood sugar/ });
  await expect(fbsRow).toContainText(`₦${Number(naira).toLocaleString("en-NG")}`);

  // ── Potassium: adults (default) + children 1 to under 18 years ──────────
  await eucr.click();
  const potassium = page.getByRole("article").filter({ hasText: "Potassium" });
  await potassium.getByRole("button", { name: "Edit ranges" }).click();
  const dialog = page.getByRole("dialog");
  // A known start every run: clear the rows, then enter adults and children afresh.
  const removes = dialog.getByRole("button", { name: "Remove" });
  while ((await removes.count()) > 0) await removes.first().click();
  await dialog.getByRole("button", { name: "Add a row" }).click(); // starts at 18 years
  await dialog.getByLabel("Row 1: low").fill("3.5");
  await dialog.getByLabel("Row 1: high").fill("5.1");
  await dialog.getByLabel("Row 1: critical low").fill("2.8");
  await dialog.getByLabel("Row 1: critical high").fill("6.2");
  await dialog.getByRole("button", { name: "Add a row" }).click();
  await dialog.getByLabel("Row 2: from age", { exact: true }).fill("1");
  await dialog.getByLabel("Row 2: to age", { exact: true }).fill("18");
  await dialog.getByLabel("Row 2: low").fill("3.4");
  await dialog.getByLabel("Row 2: high").fill("4.7");
  await dialog.getByRole("button", { name: "Save ranges" }).click();
  await expect(dialog).toBeHidden();

  const child = potassium.getByRole("row", { name: /1 y to under 18 y/ });
  await expect(child).toContainText("3.4 – 4.7");
  await expect(potassium.getByRole("row", { name: /18 y and over/ })).toContainText("< 2.8");

  // Overlapping rows are refused with a plain message, nothing saved.
  await potassium.getByRole("button", { name: "Edit ranges" }).click();
  await dialog.getByRole("button", { name: "Add a row" }).click();
  await dialog.getByLabel("Row 3: low").fill("1");
  await dialog.getByRole("button", { name: "Save ranges" }).click();
  await expect(dialog.getByRole("alert")).toContainText("Two rows cover the same patients");
});

test("Manager adds the lab's own Haematology test, then a choice field", async ({
  page,
}, testInfo) => {
  const code = `HB${testInfo.project.name.slice(0, 1).toUpperCase()}${Date.now().toString(36).slice(-4).toUpperCase()}`;
  await page.goto("/l/tavnit/sign-in");
  await page
    .getByLabel("Email")
    .fill(`e2e-catalogue-manager-${testInfo.project.name}@tavnit-labs.example`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  // A code from the next 30-second step: the first test in this file used this one.
  await page.getByLabel("6-digit code").fill(totp(SECRET, Date.now() + 30_000));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);

  await page.getByRole("link", { name: "Catalogue", exact: true }).click();
  await page.getByRole("link", { name: "Add a test" }).click();
  await page.getByLabel("Section").selectOption("haematology");
  await page.getByLabel(/^Code/).first().fill(code);
  await page.getByLabel("Name", { exact: true }).first().fill(`Haemoglobin only ${code}`);
  await page.getByLabel("Specimen", { exact: true }).selectOption("new");
  await page.getByLabel(/Specimen name/).fill("Whole blood");
  await page.getByLabel(/Container/).fill("EDTA (purple top)");
  await page.getByLabel(/Turnaround/).fill("30");
  await page.getByLabel(/Price/).fill("800");
  await page.getByLabel(/^Code/).nth(1).fill("HB");
  await page.getByLabel("Name", { exact: true }).nth(1).fill("Haemoglobin");
  await page.getByLabel(/^Unit/).fill("g/dL");
  await page.getByLabel("Decimal places").fill("1");
  await page.getByRole("button", { name: "Add test" }).click();

  // The editor opens: the new test, in Haematology, ready for ranges.
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(`Haemoglobin only ${code}`);
  await expect(page.getByText(/Haematology · Whole blood/)).toBeVisible();
  await expect(page.getByText("No reference range: results won't be flagged.")).toBeVisible();

  await page.getByRole("button", { name: "Add a result field" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel(/^Code/).fill("ABO");
  await dialog.getByLabel("Name", { exact: true }).fill("Blood group");
  await dialog.getByLabel("Result is").selectOption("choice");
  await dialog.getByLabel(/Answers/).fill("A+, A-, B+, B-, AB+, AB-, O+, O-");
  await dialog.getByRole("button", { name: "Add field" }).click();
  await expect(page.getByText("A+ · A- · B+ · B- · AB+ · AB- · O+ · O-")).toBeVisible();

  // It's in the catalogue, under Haematology.
  await page.getByRole("link", { name: "← Catalogue" }).click();
  await expect(page.getByRole("heading", { name: "Haematology" })).toBeVisible();
  await expect(page.getByRole("row", { name: new RegExp(code) })).toContainText("₦800");

  // ── Organisms and antibiotics (PAGES 31, decision 056) ─────────────────
  await page.getByRole("link", { name: "Organisms and antibiotics" }).click();
  const loadLists = page.getByRole("button", { name: "Load the default lists" });
  const ecoli = page.getByRole("cell", { name: "Escherichia coli", exact: true });
  await expect(loadLists.or(ecoli)).toBeVisible();
  if (await loadLists.isVisible()) await loadLists.click();
  await expect(ecoli).toBeVisible();
  await expect(page.getByRole("listitem", { name: "Urine, Gram-negative" })).toContainText(
    "Nitrofurantoin",
  );
});
