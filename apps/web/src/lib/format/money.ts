/**
 * Money is whole kobo everywhere (CLAUDE.md "Money in integer kobo"). People see and
 * type naira; these are the only two places that convert.
 */
const wholeNaira = new Intl.NumberFormat("en-NG", {
  style: "currency",
  currency: "NGN",
  maximumFractionDigits: 0,
});
const withKobo = new Intl.NumberFormat("en-NG", {
  style: "currency",
  currency: "NGN",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** 250000 → "₦2,500"; 250050 → "₦2,500.50" (never "₦2,500.5"). */
export function formatKobo(kobo: number): string {
  return kobo % 100 === 0 ? wholeNaira.format(kobo / 100) : withKobo.format(kobo / 100);
}

/**
 * What a person typed, in naira ("2,500", "2500.50"), to whole kobo; null if it
 * isn't a sensible amount. Parsed as text, never through floating point, so
 * "0.29" is 29 kobo, not 28.999….
 */
export function nairaToKobo(input: string): number | null {
  const cleaned = input.trim().replace(/[₦,\s]/g, "");
  const match = /^(\d{1,9})(?:\.(\d{1,2}))?$/.exec(cleaned);
  if (!match) return null;
  const whole = Number(match[1]);
  const fraction = Number((match[2] ?? "").padEnd(2, "0"));
  return whole * 100 + fraction;
}

/** 250050 → "2500.50", for putting a price back into a form field. */
export function koboToNairaInput(kobo: number): string {
  const whole = Math.floor(kobo / 100);
  const fraction = kobo % 100;
  return fraction === 0 ? String(whole) : `${whole}.${String(fraction).padStart(2, "0")}`;
}
