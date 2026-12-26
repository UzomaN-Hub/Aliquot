import path from "node:path";

import type { Page } from "@playwright/test";

/**
 * Screenshots for the user manual (decision 075). The browser tests walk the real
 * flows; with MANUAL=1 they also save a screenshot at each key step, so the manual
 * always shows the app as it is. In normal runs `snap` does nothing.
 *
 * The manual is for the owner only: docs/manual is gitignored, and it is captured on
 * the owner's own computer, never in CI (an artifact on a public repo can be read):
 *   $env:MANUAL="1"; pnpm e2e --project=chromium lab-request manual
 */
export const MANUAL = process.env.MANUAL === "1";

// Tests run from apps/web; the manual lives at the repo root.
const IMAGES = path.resolve(process.cwd(), "../../docs/manual/images");

export async function snap(page: Page, name: string): Promise<void> {
  if (!MANUAL) return;
  await page.waitForLoadState("networkidle").catch(() => {});
  await page.waitForTimeout(700); // let the quiet entrances finish (decision 020)
  await page.screenshot({ path: path.join(IMAGES, `${name}.png`), fullPage: true });
}

/** A birth date that differs on every manual run, so the walkthrough's fictional
 *  patient never matches an earlier one (duplicates: same name and birth date). */
export function freshBirthDate(): string {
  const now = Date.now();
  const year = 1960 + (Math.floor(now / 1000) % 40);
  const month = String(1 + (Math.floor(now / 60_000) % 12)).padStart(2, "0");
  const day = String(1 + (Math.floor(now / 3_600) % 28)).padStart(2, "0");
  return `${year}-${month}-${day}`;
}
