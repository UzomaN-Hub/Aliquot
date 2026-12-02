/** How catalogue numbers read: turnaround times and age bands. */

const DAYS_PER_YEAR = 365;
const DAYS_PER_MONTH = 30;

/** 240 → "4 h", 90 → "1 h 30 min", 45 → "45 min", 2880 → "2 days". */
export function formatTat(minutes: number): string {
  if (minutes % 1440 === 0) {
    const days = minutes / 1440;
    return `${days} ${days === 1 ? "day" : "days"}`;
  }
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours === 0) return `${rest} min`;
  return rest === 0 ? `${hours} h` : `${hours} h ${rest} min`;
}

export type AgeUnit = "days" | "months" | "years";

/** An age in days as the largest whole unit: 6570 → { 18, "years" }. */
export function splitAge(days: number): { value: number; unit: AgeUnit } {
  if (days !== 0 && days % DAYS_PER_YEAR === 0)
    return { value: days / DAYS_PER_YEAR, unit: "years" };
  if (days !== 0 && days % DAYS_PER_MONTH === 0) {
    return { value: days / DAYS_PER_MONTH, unit: "months" };
  }
  return { value: days, unit: "days" };
}

export function toDays(value: number, unit: AgeUnit): number {
  if (unit === "years") return value * DAYS_PER_YEAR;
  if (unit === "months") return value * DAYS_PER_MONTH;
  return value;
}

function ageText(days: number): string {
  const { value, unit } = splitAge(days);
  const short = unit === "years" ? "y" : unit === "months" ? "mo" : value === 1 ? "day" : "days";
  return `${value} ${short}`;
}

/** 6570–null → "18 y and over"; 0–365 → "Under 1 y"; 365–6570 → "1 y to under 18 y". */
export function formatAgeBand(minDays: number, maxDays: number | null): string {
  if (maxDays === null) return minDays === 0 ? "All ages" : `${ageText(minDays)} and over`;
  if (minDays === 0) return `Under ${ageText(maxDays)}`;
  return `${ageText(minDays)} to under ${ageText(maxDays)}`;
}

export const sexLabels = { M: "Male", F: "Female", any: "Any sex" } as const;
