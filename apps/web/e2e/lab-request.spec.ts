import { expect, test, type Browser } from "@playwright/test";

import { freshBirthDate, MANUAL, snap } from "./support/manual";
import { totp } from "./support/totp";

/**
 * Front desk, slice 2 (PAGES 15-16, FLOWS §3, decision 031): a Manager prices FBS;
 * front desk registers a patient, adds the referring doctor, requests FBS as STAT,
 * gets a lab number and records payment by POS. Price shown = price charged.
 */
const PASSWORD = "tavnit-dev-2026"; // fictional, from dev_db.py
const SECRET = "MFRGGZDFMZTWQ2LKNNWG23TPOBYXE43U"; // E2E_STAFF_TOTP_SECRET in e2e_seed.py
const DESK = "blessing@tavnit-labs.example";
const SCIENTIST = "chidinma@tavnit-labs.example"; // Chemical Pathology, from dev_db.py

async function priceFbs(browser: Browser, project: string) {
  const context = await browser.newContext();
  const page = await context.newPage();
  await page.goto("/l/tavnit/sign-in");
  await page.getByLabel("Email").fill(`e2e-request-manager-${project}@tavnit-labs.example`);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByLabel("6-digit code").fill(totp(SECRET));
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);
  await page.getByRole("link", { name: "Catalogue", exact: true }).click();
  const copy = page.getByRole("button", { name: "Copy the default tests" });
  const fbs = page.getByRole("link", { name: /Fasting blood sugar/ });
  await expect(copy.or(fbs)).toBeVisible();
  if (await copy.isVisible()) await copy.click();
  await fbs.click();
  await page.getByLabel("Price (₦)").fill("1500");
  await page.getByRole("button", { name: "Save changes" }).click();
  await expect(page.getByText("Saved.")).toBeVisible();
  await context.close();
}

test("Front desk requests FBS as STAT, gets a lab number and takes payment", async ({
  page,
  browser,
}, testInfo) => {
  if (MANUAL) test.setTimeout(300_000); // screenshots, and a worklist that may poll
  await priceFbs(browser, testInfo.project.name);
  // A suffix keeps test patients apart; the manual's walkthrough uses a plain name
  // and a fresh birth date instead (decision 075).
  const run = MANUAL
    ? ""
    : `${testInfo.project.name.slice(0, 2)}${Date.now().toString(36).slice(-5)}`;
  const digits = String(Date.now()).slice(-7);
  // The manual runs on a database that keeps earlier runs: a first name from a short
  // list, by the minute, keeps each run's fictional patient apart (decision 075).
  const firstNames = ["Emeka", "Chidi", "Tunde", "Obinna", "Kelechi", "Nnamdi", "Segun"];
  const first = MANUAL ? firstNames[Math.floor(Date.now() / 60_000) % firstNames.length] : "Emeka";

  // ── Front desk: register the patient ────────────────────────────────────
  await page.goto("/l/tavnit/sign-in");
  await page.getByLabel("Email").fill(DESK);
  await page.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("link", { name: "Patients", exact: true }).click();
  await page.getByRole("link", { name: "Register a patient" }).click();
  await page.getByLabel("Surname").fill("Okonkwo");
  await page.getByLabel("Other names").fill(`${first}${run}`);
  await page.getByLabel("Sex").selectOption("M");
  await page.getByLabel("Date of birth").fill(MANUAL ? freshBirthDate() : "1975-08-21");
  await page.getByLabel(/^Phone/).fill(`0807 ${digits.slice(0, 3)} ${digits.slice(3)}`);
  await snap(page, "front-desk-1-register-patient");
  await page.getByRole("button", { name: "Register patient" }).click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(`OKONKWO, ${first}${run}`);

  // ── New request: a doctor, FBS, STAT ────────────────────────────────────
  await page.getByRole("link", { name: "New request" }).click();
  await page.getByRole("button", { name: "Add a doctor" }).click();
  const dialog = page.getByRole("dialog");
  // The manual's walkthrough uses a natural full name (decision 075); tests a suffix.
  const surnames = ["Eze", "Okafor", "Nwosu", "Bello", "Adeyemi", "Okeke", "Danjuma"];
  const doctor = MANUAL
    ? `Dr Adaobi ${surnames[Math.floor(Date.now() / 60_000) % surnames.length]}`
    : `Dr Adaobi ${run}`;
  await dialog.getByLabel("Name").fill(doctor);
  await dialog.getByLabel("Hospital or clinic").fill("Lagoon Clinic");
  await dialog.getByRole("button", { name: "Add doctor" }).click();
  await expect(page.getByText(`${doctor} · Lagoon Clinic`).first()).toBeVisible();

  await page.getByLabel(/Fasting blood sugar/).check();
  await expect(page.getByText("1 test · ₦1,500")).toBeVisible();
  await page.getByLabel(/STAT/).check();
  await page.getByLabel(/Clinical details/).fill("Polyuria and thirst for 2 weeks");
  await snap(page, "front-desk-2-new-request");
  await page.getByRole("button", { name: "Create request" }).click();

  // ── The request: lab number, awaiting payment, then paid ────────────────
  const labNo = page.getByRole("heading", { level: 1 });
  await expect(labNo).toHaveText(/^\d{6}-\d{4}$/);
  await expect(page.getByText("STAT: urgent, first on the bench.")).toBeVisible();
  await expect(page.getByText(`${doctor} · Lagoon Clinic`).first()).toBeVisible();
  await expect(page.getByText(/Awaiting payment: ₦1,500/)).toBeVisible();
  expect(page.url()).not.toContain(first); // only ids in the address

  await page.getByLabel("Paid by").selectOption("pos");
  await snap(page, "front-desk-3-take-payment");
  await page.getByRole("button", { name: "Record payment of ₦1,500" }).click();
  await expect(page.getByText(/Paid ₦1,500 by POS/)).toBeVisible();

  // ── Labels: one per container, then printed ─────────────────────────────
  const number = (await labNo.textContent()) ?? "";
  await expect(page.getByText(`${number}-CP1`)).toBeVisible(); // containers to collect
  await page.getByRole("link", { name: "Print labels" }).click();
  await expect(page.getByRole("heading", { name: "1 label" })).toBeVisible();
  const label = page.getByRole("figure", { name: `Label ${number}-CP1` });
  await expect(label).toContainText(`OKONKWO, ${first}${run}`);
  await expect(label).toContainText("STAT");
  await expect(label).toContainText("FBS");
  await page.evaluate(() => {
    window.print = () => {}; // the browser's print dialog can't be clicked in a test
  });
  await snap(page, "front-desk-4-labels");
  await page.getByRole("button", { name: "Print labels" }).click();
  await expect(page.getByRole("button", { name: "Print labels" })).toBeEnabled();
  await page.getByRole("link", { name: "← Request" }).click();

  // ── Collected at the desk, then received at the bench (decision 035) ────
  const tube = page.getByRole("listitem", { name: `Container ${number}-CP1` });
  await tube.getByRole("button", { name: "Mark collected" }).click();
  await expect(tube.getByText(/^Collected /)).toBeVisible();

  // The section's worklist is open on another computer (decision 036).
  const watching = await browser.newContext();
  const watcher = await watching.newPage();
  await watcher.goto("/l/tavnit/sign-in");
  await watcher.getByLabel("Email").fill(SCIENTIST);
  await watcher.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await watcher.getByRole("button", { name: "Sign in" }).click();
  await watcher.getByRole("link", { name: "Worklist", exact: true }).click();
  // The manual is captured on a laptop, where the live stream may not connect through
  // the dev proxy; the list then refreshes itself every 30 s. Tests require live.
  if (!MANUAL) await expect(watcher.getByText(/Live: new samples appear/)).toBeVisible();
  await expect(watcher.getByRole("row", { name: `Sample ${number}-CP1` })).toHaveCount(0);

  const bench = await browser.newContext();
  const scientist = await bench.newPage();
  await scientist.goto("/l/tavnit/sign-in");
  await scientist.getByLabel("Email").fill(SCIENTIST);
  await scientist.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await scientist.getByRole("button", { name: "Sign in" }).click();
  await scientist.getByRole("link", { name: "Reception", exact: true }).click();
  // A USB scanner types the barcode and presses Enter.
  await scientist.getByLabel("Barcode").fill(`${number}-CP1`);
  await scientist.getByLabel("Barcode").press("Enter");
  const found = scientist.getByRole("region", { name: `Sample ${number}-CP1` });
  await expect(found).toContainText(`OKONKWO, ${first}${run}`);
  await snap(scientist, "lab-scientist-1-receive-sample");
  await scientist.getByRole("button", { name: "Receive sample" }).click();
  await expect(scientist.getByText(new RegExp(`^Received ${number}-CP1, due`))).toBeVisible();
  await expect(scientist.getByLabel("Barcode")).toBeFocused();
  await bench.close();

  // ...and the sample appears on that worklist by itself: no reload (the Stage 6 gate).
  const arrived = watcher.getByRole("row", { name: `Sample ${number}-CP1` });
  await expect(arrived).toBeVisible({ timeout: MANUAL ? 45_000 : 10_000 });
  await expect(arrived).toContainText(`OKONKWO, ${first}${run}`);
  await expect(arrived).toContainText("STAT");
  await snap(watcher, "lab-scientist-2-worklist");

  // ── Results (Stage 7, decision 037): a critical glucose, flagged and saved ──
  await arrived.getByRole("link", { name: `Enter results for ${number}-CP1` }).click();
  const glucose = watcher.getByLabel("Glucose (fasting) result");
  await glucose.fill("1.9");
  const glucoseRow = watcher.getByRole("row").filter({ has: glucose });
  await expect(glucoseRow).toContainText("CL"); // letters, not colour alone
  await expect(watcher.getByText(/Critical\. Phone the requesting doctor now/)).toBeVisible();
  await snap(watcher, "lab-scientist-3-enter-results");
  await watcher.getByRole("button", { name: "Save results" }).click();
  await expect(watcher.getByText(/All results are in/)).toBeVisible();
  await expect(glucose).toHaveValue("1.9"); // what the server stored
  await watcher.getByRole("link", { name: "← Worklist" }).click();
  await expect(watcher.getByRole("row", { name: `Sample ${number}-CP1` })).toHaveCount(0);
  await watching.close();

  // ── Verify and release (Stage 8, decision 038): Milestone 1 ─────────────
  const office = await browser.newContext();
  const chief = await office.newPage();
  await chief.goto("/l/tavnit/sign-in");
  await chief.getByLabel("Email").fill(`e2e-chief-${testInfo.project.name}@tavnit-labs.example`);
  await chief.getByLabel("Password", { exact: true }).fill(PASSWORD);
  await chief.getByRole("button", { name: "Sign in" }).click();
  await chief.getByLabel("6-digit code").fill(totp(SECRET));
  await chief.getByRole("button", { name: "Sign in" }).click();
  // Home shows the Chief Scientist's section and what waits to be verified (decision 054).
  const chemHome = chief.getByRole("region", { name: "Chemical Pathology" });
  await expect(chemHome.getByText("To verify")).toBeVisible();
  await snap(chief, "chief-scientist-1-home");
  await chemHome.getByRole("link", { name: "Open verification" }).click();
  await chief.getByRole("link", { name: `Review ${number}-CP1` }).click();
  const reviewed = chief.getByRole("row").filter({ hasText: "Glucose (fasting)" });
  await expect(reviewed).toContainText("1.9");
  await expect(reviewed).toContainText("CL");
  await expect(chief.getByText(/Entered by /)).toBeVisible();
  await snap(chief, "chief-scientist-2-review");
  await chief.getByRole("button", { name: "Verify and release" }).click();
  await expect(chief.getByText(/Verified and released\. Verified by E2E Chief/)).toBeVisible();
  await snap(chief, "chief-scientist-3-released");
  // The PDF is made by the worker after release (decision 041); this run has no worker,
  // so the report shows as on its way.
  await expect(chief.getByRole("heading", { name: "Report" })).toBeVisible();
  await expect(
    chief.getByText("Making the report. It appears here in a few seconds."),
  ).toBeVisible();

  // ── Amend after release (decision 039): a reason, and the old value kept ─
  await chief.getByRole("link", { name: "Amend results" }).click();
  await chief.getByLabel("Glucose (fasting) result").fill("2.1");
  await chief.getByLabel("Reason for the amendment").fill("Re-run on a fresh aliquot.");
  await snap(chief, "chief-scientist-4-amend");
  await chief.getByRole("button", { name: "Save amendment" }).click();
  await expect(chief.getByText(/^Amended\. The old values are kept/)).toBeVisible();
  await chief.getByRole("link", { name: "← Review" }).click();
  const amendedRow = chief.getByRole("row").filter({ hasText: "Glucose (fasting)" });
  await expect(amendedRow).toContainText("2.1");
  await expect(amendedRow).toContainText("was 1.9");
  await expect(chief.getByText("Reason for amendment: Re-run on a fresh aliquot.")).toBeVisible();

  // ── Critical alert (FLOWS §6, decision 045): the Chief Scientist acknowledges ─
  await expect(
    chief.getByText(/critical results? (is|are) waiting to be acknowledged/),
  ).toBeVisible();
  await chief.getByRole("link", { name: "Open alerts" }).click();
  // Only the open alert: the 1.9 one was withdrawn by the amendment and is listed
  // under "Closed in the last 7 days".
  const alertRow = chief
    .getByRole("region", { name: /^Waiting/ })
    .getByRole("listitem", { name: `Glucose (fasting) for OKONKWO, ${first}${run}` });
  await expect(alertRow).toContainText("2.1"); // the amended value: still critical
  await expect(alertRow).toContainText("With the Chief Scientists");
  await snap(chief, "chief-scientist-5-critical-alert");
  await alertRow.getByRole("button", { name: "Acknowledge" }).click();
  await chief.getByRole("button", { name: "Phoned the requesting doctor" }).click();
  await chief.getByRole("dialog").getByRole("button", { name: "Acknowledge" }).click();
  await expect(chief.getByText(/Acknowledged: Glucose \(fasting\)/)).toBeVisible();
  const closed = chief.getByRole("region", { name: "Closed in the last 7 days" });
  await expect(
    closed.getByRole("listitem", { name: `Glucose (fasting) for OKONKWO, ${first}${run}` }),
  ).toHaveCount(2); // the withdrawn 1.9 and the acknowledged 2.1
  await chief.goBack();

  await chief.getByRole("link", { name: "← Verification" }).click();
  await expect(chief.getByRole("row", { name: `Sample ${number}-CP1` })).toHaveCount(0);
  await office.close();

  await page.reload();
  await expect(tube).toContainText("Released"); // entered, verified and released
  // Front Desk prints released reports for patients who collect them (decision 042).
  // No worker runs here, so the report is still being made.
  await tube.getByRole("link", { name: "Print report" }).click();
  await expect(page.getByText("The report is still being made.")).toBeVisible();
  await page.getByRole("link", { name: "← Request" }).click();

  // ── The patient's own link (FLOWS §7, decision 043) ─────────────────────
  await tube.getByRole("button", { name: "Result link" }).click();
  await page.getByRole("button", { name: "Make the link" }).click();
  const linkText = await page.getByLabel("Patient result link").textContent();
  expect(linkText).toContain("/r#");
  // Decision 061: sent from the lab's own WhatsApp, the message ready.
  await expect(page.getByRole("link", { name: "Send by WhatsApp" })).toHaveAttribute(
    "href",
    /^https:\/\/wa\.me\/\d+\?text=Hello/,
  );
  await snap(page, "front-desk-5-result-link");
  await page.keyboard.press("Escape");

  // ── Front Desk's Home lists it (PAGES 9, decision 053) ───────────────────
  await page.getByRole("navigation", { name: "Main" }).getByRole("link", { name: "Home" }).click();
  const ready = page
    .getByRole("region", { name: /^Results ready to give out/ })
    .getByRole("listitem", { name: new RegExp(`OKONKWO, ${first}${run}`) });
  await expect(ready.getByRole("link", { name: "Print report" })).toBeVisible();
  await expect(ready.getByText(/Link made/)).toBeVisible(); // the link just made
  await snap(page, "front-desk-6-home");
  await ready.getByRole("link", { name: `OKONKWO, ${first}${run}` }).click(); // back to the request

  const patient = await page.context().browser()!.newPage(); // the patient's own phone
  await patient.setViewportSize({ width: 390, height: 844 }); // a phone
  // The link's path and #token, opened on the address this run uses (the API builds
  // links from its own PUBLIC_WEB_URL, which can differ on a laptop).
  const made = new URL(linkText!.trim());
  await patient.goto(new URL(made.pathname + made.search + made.hash, page.url()).href);
  await expect(patient.getByRole("heading", { name: "Your results." })).toBeVisible();
  await expect(patient.getByText("OKONKWO")).toHaveCount(0); // nothing before the digits
  await snap(patient, "patient-1-open-link");
  const digitsField = patient.getByLabel("Last 4 digits of your phone number");
  await digitsField.fill("0000");
  await patient.getByRole("button", { name: "See my results" }).click();
  await expect(patient.getByText(/Those digits don't match\. 4 tries left/)).toBeVisible();
  await digitsField.fill(digits.slice(-4));
  await patient.getByRole("button", { name: "See my results" }).click();
  await expect(patient.getByText(`OKONKWO, ${first}${run}`, { exact: false })).toBeVisible();
  await expect(patient.getByText("Glucose (fasting)")).toBeVisible();
  await snap(patient, "patient-2-results");
  await expect(
    patient.getByText("The PDF is still being prepared.", { exact: false }),
  ).toBeVisible();
  await patient.close();

  // ── The patient's history shows it, paid ────────────────────────────────
  await page.getByRole("link", { name: `← OKONKWO, ${first}${run}` }).click();
  const row = page.getByRole("row").filter({ hasText: number });
  await expect(row).toContainText("Paid");
  await expect(row).toContainText("FBS");
});
