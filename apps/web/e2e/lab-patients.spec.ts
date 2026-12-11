import { expect, test } from "@playwright/test";

/**
 * Front desk, first slice (PAGES 12-14, FLOWS §3, decision 029): register a patient,
 * find them again despite a misspelling, and be stopped from registering them twice.
 * Blessing is Tavnit Labs' seeded Front Desk (no 2FA for her role).
 */
const DESK = { email: "blessing@tavnit-labs.example", password: "tavnit-dev-2026" };

test("Front desk registers a patient, finds them with a typo, avoids a duplicate", async ({
  page,
}, testInfo) => {
  // A first name unique to this run, so earlier runs and browsers don't interfere.
  const first = `Adaeze${testInfo.project.name.slice(0, 2)}${Date.now().toString(36).slice(-4)}`;
  // A phone unique to this run too: the same phone IS a possible duplicate (FLOWS §3).
  const digits = String(Date.now()).slice(-7);
  const phone = `0809 ${digits.slice(0, 3)} ${digits.slice(3)}`;

  await page.goto("/l/tavnit/sign-in");
  await page.getByLabel("Email").fill(DESK.email);
  await page.getByLabel("Password", { exact: true }).fill(DESK.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);

  // ── Register ────────────────────────────────────────────────────────────
  await page.getByRole("link", { name: "Patients", exact: true }).click();
  await page.getByRole("link", { name: "Register a patient" }).click();
  await page.getByLabel("Surname").fill("Nwachukwu");
  await page.getByLabel("Other names").fill(first);
  await page.getByLabel("Sex").selectOption("F");
  await page.getByLabel("Date of birth").fill("1988-03-09");
  await page.getByLabel(/^Phone/).fill(phone);
  await page.getByRole("button", { name: "Register patient" }).click();

  await expect(page.getByRole("heading", { level: 1 })).toHaveText(`NWACHUKWU, ${first}`);
  await expect(page.getByText(phone)).toBeVisible();
  const profileUrl = page.url();
  // Nothing about the patient in the address: only an id.
  expect(profileUrl).not.toContain(first.toLowerCase());

  // ── Find them again, misspelt ───────────────────────────────────────────
  await page.getByRole("link", { name: "← Patients" }).click();
  await page.getByLabel("Find a patient").fill(`nwachuku ${first}`);
  const found = page.getByRole("link", { name: `NWACHUKWU, ${first}` });
  await expect(found).toBeVisible();
  expect(page.url()).toMatch(/\/l\/tavnit\/patients$/); // the search text never enters the URL

  // ── The same person again: the duplicate is caught ──────────────────────
  await page.getByRole("link", { name: "Register a patient" }).click();
  await page.getByLabel("Surname").fill("NWACHUKWU");
  await page.getByLabel("Other names").fill(first.toLowerCase());
  await page.getByLabel("Sex").selectOption("F");
  await page.getByLabel("Date of birth").fill("1988-03-09");
  await page.getByRole("button", { name: "Register patient" }).click();
  await expect(
    page.getByRole("heading", { name: "Is this someone you already have?" }),
  ).toBeVisible();
  await page.getByRole("link", { name: `NWACHUKWU, ${first}` }).click();
  await expect(page).toHaveURL(profileUrl);
});
