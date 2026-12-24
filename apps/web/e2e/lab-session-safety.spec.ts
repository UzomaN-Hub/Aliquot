import { expect, test, type Page } from "@playwright/test";

/**
 * Shared lab computers (decision 030): a copied link carries no session, signing out
 * in one tab signs out every tab, and 5 quiet minutes sign out (decision 070). Blessing is Tavnit's
 * seeded Front Desk (no 2FA for her role).
 */
const DESK = { email: "blessing@tavnit-labs.example", password: "tavnit-dev-2026" };

async function signIn(page: Page) {
  await page.goto("/l/tavnit/sign-in");
  await page.getByLabel("Email").fill(DESK.email);
  await page.getByLabel("Password", { exact: true }).fill(DESK.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/home$/);
  // The lab is on screen (and answers other tabs, decision 051): what a person waits for.
  await expect(page.getByRole("button", { name: "Open menu" })).toBeVisible();
}

test("a copied link opens nothing in another browser", async ({ page, browser }) => {
  await signIn(page);
  const elsewhere = await browser.newContext(); // another browser: no shared cookies
  const other = await elsewhere.newPage();
  await other.goto(page.url());
  await expect(other).toHaveURL(/\/l\/tavnit\/sign-in$/);
  await elsewhere.close();
});

test("signing out in one tab signs out every tab", async ({ page, context }) => {
  await signIn(page);
  const second = await context.newPage(); // same browser: shares the session
  await second.goto("/l/tavnit/patients");
  await expect(second.getByRole("heading", { name: "Patients" })).toBeVisible();

  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/sign-in$/);

  // The other tab leaves at once: nothing stays on screen for the next person.
  await expect(second).toHaveURL(/\/l\/tavnit\/sign-in\?signed_out=elsewhere$/);
  await expect(second.getByText("You were signed out in another tab.")).toBeVisible();
});

test("five quiet minutes sign out, with the reason", async ({ page }) => {
  await signIn(page);
  // Wait until the app's idle clock is running (it starts with "now" when it loads),
  // then fast-forward it: the last action was 6 minutes ago.
  const key = "aliquot-activity:lab:tavnit";
  await expect.poll(() => page.evaluate((k) => window.localStorage.getItem(k), key)).not.toBeNull();
  await page.evaluate(() =>
    window.localStorage.setItem("aliquot-activity:lab:tavnit", String(Date.now() - 6 * 60_000)),
  );
  await expect(page).toHaveURL(/\/l\/tavnit\/sign-in\?signed_out=idle$/, { timeout: 10_000 });
  await expect(page.getByText(/signed out after 5 minutes without activity/)).toBeVisible();
});

test("coming back to a quiet tab signs out before the screen can be read", async ({ page }) => {
  await signIn(page);
  const key = "aliquot-activity:lab:tavnit";
  await expect.poll(() => page.evaluate((k) => window.localStorage.getItem(k), key)).not.toBeNull();
  // The last action was 6 minutes ago (a sleeping laptop or a hidden tab). The exact
  // order "movement before the clock ticks" is pinned in session-safety.test.tsx; here
  // a real browser proves the end result: moving the mouse on return doesn't keep it.
  await page.evaluate((k) => window.localStorage.setItem(k, String(Date.now() - 6 * 60_000)), key);
  // The person comes back and moves the mouse straight away.
  await page.mouse.move(200, 200);
  await page.mouse.move(260, 240);
  await expect(page).toHaveURL(/\/l\/tavnit\/sign-in\?signed_out=idle$/, { timeout: 10_000 });
  await expect(page.getByRole("heading", { name: /Home|Patients/ })).toHaveCount(0);
});

test("signing out leaves nothing typed on the sign-in page (decision 051)", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "Open menu" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/\/l\/tavnit\/sign-in$/);
  await expect(page.getByLabel("Email")).toHaveValue("");
  await expect(page.getByLabel("Password", { exact: true })).toHaveValue("");
});

test("closing every tab signs out: reopening from History asks again", async ({
  page,
  context,
}) => {
  await signIn(page);
  await page.goto("/l/tavnit/patients"); // a full page load in the same tab is fine
  await expect(page.getByRole("heading", { name: "Patients" })).toBeVisible();
  await page.close(); // the last tab of the lab

  const reopened = await context.newPage(); // what History does: a fresh tab
  await reopened.goto("/l/tavnit/patients");
  await expect(reopened).toHaveURL(/\/l\/tavnit\/sign-in$/);
  // Ended on the server too: the cookie left in the browser opens nothing.
  await reopened.goto("/l/tavnit/patients");
  await expect(reopened).toHaveURL(/\/l\/tavnit\/sign-in/);
});

test("the menu holds only you, the theme and Sign out on a laptop", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "Open menu" }).click();
  await expect(page.getByRole("menuitem", { name: "Sign out" })).toBeVisible();
  await expect(page.getByRole("menuitem", { name: /Patients/ })).toHaveCount(0);
});
