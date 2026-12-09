/**
 * Live preview of flags and calculated values while typing (decision 037).
 *
 * The SERVER is the authority: it rounds, flags and calculates again on save, and
 * what it stores is what's reported. This copy only lets the scientist see a flag the
 * moment a value is typed. Same rules as app/modules/results/clinical.py, checked by
 * the same hand-worked cases in clinical.test.ts.
 */
import type { ResultFlag } from "@/components/ui/flag";

export type RangeShown = {
  low: number | null;
  high: number | null;
  critical_low: number | null;
  critical_high: number | null;
};

/** A number as typed: digits, one optional point, an optional minus. Commas allowed. */
const NUMBER = /^-?\d+(\.\d+)?$/;

export function parseNumber(raw: string): string | null {
  const text = raw.trim().replaceAll(",", "");
  return NUMBER.test(text) ? text : null;
}

/** Round half up on the decimal digits themselves (no float error: 4.25 → 4.3). */
export function roundHalfUp(text: string, decimals: number): string {
  const negative = text.startsWith("-");
  const [whole = "0", fraction = ""] = (negative ? text.slice(1) : text).split(".");
  const padded = (fraction + "0".repeat(decimals + 1)).slice(0, decimals + 1);
  let digits = BigInt(whole + padded.slice(0, decimals));
  if (Number(padded[decimals]) >= 5) digits += BigInt(1);
  const raw = digits.toString().padStart(decimals + 1, "0");
  const out = decimals > 0 ? `${raw.slice(0, -decimals)}.${raw.slice(-decimals)}` : raw;
  return negative && digits !== BigInt(0) ? `-${out}` : out;
}

/** Critical limits inclusive, normal limits exclusive; no range → no flag. */
export function flagFor(value: number, range: RangeShown | null): ResultFlag | null {
  if (!range) return null;
  if (range.critical_low !== null && value <= range.critical_low) return "CL";
  if (range.critical_high !== null && value >= range.critical_high) return "CH";
  if (range.low !== null && value < range.low) return "L";
  if (range.high !== null && value > range.high) return "H";
  return "N";
}

export type Calculated = { value: number | null; note: string | null };

/** Haematology (decision 047): absolute count = WBC × percentage / 100. */
const ABSOLUTE_FROM: Record<string, [string, string]> = {
  abs_neutrophils: ["NEUTP", "neutrophil"],
  abs_lymphocytes: ["LYMPHP", "lymphocyte"],
  abs_monocytes: ["MONOP", "monocyte"],
  abs_eosinophils: ["EOSP", "eosinophil"],
  abs_basophils: ["BASOP", "basophil"],
};

export const DIFFERENTIAL = ["NEUTP", "LYMPHP", "MONOP", "EOSP", "BASOP"] as const;

/**
 * The differential's total once all five percentages are typed (null before), and
 * whether it is off: each is rounded to 0.1, so 99–101 is accepted, as on the server.
 */
export function differentialTotal(values: Record<string, number>): {
  total: number;
  off: boolean;
} | null {
  if (!DIFFERENTIAL.every((code) => values[code] !== undefined)) return null;
  const total = DIFFERENTIAL.reduce((sum, code) => sum + (values[code] ?? 0), 0);
  const rounded = Math.round(total * 10) / 10;
  return { total: rounded, off: Math.abs(rounded - 100) > 1.0 };
}

export function calculate(
  formula: string,
  values: Record<string, number>,
  sex: string,
  ageYears: number,
): Calculated {
  const absolute = ABSOLUTE_FROM[formula];
  if (absolute) {
    const [percentCode, cell] = absolute;
    const wbc = values.WBC;
    const percent = values[percentCode];
    if (wbc === undefined || percent === undefined) {
      return { value: null, note: `Needs the WBC and the ${cell} percentage.` };
    }
    return { value: (wbc * percent) / 100, note: null };
  }
  if (formula === "anion_gap") {
    const { NA, CL, HCO3 } = values;
    if (NA === undefined || CL === undefined || HCO3 === undefined) {
      return { value: null, note: "Needs sodium, chloride and bicarbonate." };
    }
    return { value: NA - (CL + HCO3), note: null };
  }
  if (formula === "egfr_ckd_epi_2021") {
    const creatinine = values.CREA;
    if (creatinine === undefined) return { value: null, note: "Needs creatinine." };
    if (ageYears < 18) {
      return { value: null, note: "Not calculated: eGFR (CKD-EPI) is for adults only." };
    }
    if (creatinine <= 0) return { value: null, note: "Creatinine must be above zero." };
    const scr = creatinine / 88.4;
    const [kappa, alpha, factor] = sex === "F" ? [0.7, -0.241, 1.012] : [0.9, -0.302, 1];
    const ratio = scr / kappa;
    const egfr =
      142 * Math.min(ratio, 1) ** alpha * Math.max(ratio, 1) ** -1.2 * 0.9938 ** ageYears * factor;
    return { value: egfr, note: null };
  }
  if (formula === "ldl_friedewald") {
    const { CHOL, HDL, TG } = values;
    if (CHOL === undefined || HDL === undefined || TG === undefined) {
      return { value: null, note: "Needs total cholesterol, HDL and triglycerides." };
    }
    if (TG > 4.5) {
      return {
        value: null,
        note: "Not calculated: triglycerides above 4.5 mmol/L. Measure LDL directly.",
      };
    }
    return { value: CHOL - HDL - TG / 2.2, note: null };
  }
  return { value: null, note: "Unknown calculation." };
}

/** "3.5–5.1", "≤ 21", "≥ 90": the range as a bench reads it. */
export function rangeText(range: RangeShown | null): string {
  if (!range) return "";
  const { low, high } = range;
  if (low !== null && high !== null) return `${low}–${high}`;
  if (high !== null) return `≤ ${high}`;
  if (low !== null) return `≥ ${low}`;
  return "";
}
