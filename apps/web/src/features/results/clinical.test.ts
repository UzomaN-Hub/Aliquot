import { describe, expect, it } from "vitest";

import {
  calculate,
  differentialTotal,
  flagFor,
  parseNumber,
  rangeText,
  roundHalfUp,
} from "./clinical";

/** The same hand-worked cases as app/modules/results/tests/test_clinical.py. */
const POTASSIUM = { low: 3.5, high: 5.1, critical_low: 2.8, critical_high: 6.2 };

describe("flags (preview, same rules as the server)", () => {
  it.each([
    [2.7, "CL"],
    [2.8, "CL"],
    [2.9, "L"],
    [3.5, "N"],
    [5.1, "N"],
    [5.2, "H"],
    [6.2, "CH"],
  ] as const)("potassium %s → %s", (value, expected) => {
    expect(flagFor(value, POTASSIUM)).toBe(expected);
  });

  it("no range, no flag", () => {
    expect(flagFor(500, null)).toBeNull();
  });
});

describe("rounding", () => {
  it.each([
    ["4.25", 1, "4.3"],
    ["4.249", 1, "4.2"],
    ["139.5", 0, "140"],
    ["1.005", 2, "1.01"], // where float rounding goes wrong
    ["-0.05", 1, "-0.1"],
    ["7", 2, "7.00"],
  ] as const)("%s to %s decimals → %s", (text, decimals, expected) => {
    expect(roundHalfUp(text, decimals)).toBe(expected);
  });

  it("accepts plain numbers only", () => {
    expect(parseNumber(" 1,250.5 ")).toBe("1250.5");
    expect(parseNumber("five")).toBeNull();
    expect(parseNumber("1.2.3")).toBeNull();
  });
});

describe("calculated values", () => {
  it.each([
    [70.72, "F", 50, 90],
    [88.4, "M", 60, 86],
    [176.8, "M", 70, 35],
    [53.04, "F", 30, 124],
  ] as const)("eGFR, creatinine %s, %s %s → %s", (creatinine, sex, age, expected) => {
    const result = calculate("egfr_ckd_epi_2021", { CREA: creatinine }, sex, age);
    expect(Math.round(result.value!)).toBe(expected);
  });

  it("eGFR is for adults only", () => {
    expect(calculate("egfr_ckd_epi_2021", { CREA: 40 }, "M", 12).note).toMatch(/adults only/);
  });

  it("anion gap and LDL", () => {
    expect(calculate("anion_gap", { NA: 140, CL: 104, HCO3: 24 }, "M", 40).value).toBe(12);
    expect(
      calculate("ldl_friedewald", { CHOL: 5.2, HDL: 1.3, TG: 1.1 }, "F", 40).value,
    ).toBeCloseTo(3.4, 10);
    expect(calculate("ldl_friedewald", { CHOL: 7, HDL: 1, TG: 4.6 }, "F", 40).note).toMatch(/4\.5/);
  });

  it("ranges read like a bench sheet", () => {
    expect(rangeText(POTASSIUM)).toBe("3.5–5.1");
    expect(rangeText({ low: null, high: 21, critical_low: null, critical_high: null })).toBe(
      "≤ 21",
    );
    expect(rangeText({ low: 90, high: null, critical_low: null, critical_high: null })).toBe(
      "≥ 90",
    );
  });
});

describe("haematology (decision 047)", () => {
  it("works out an absolute count from the WBC and its percentage", () => {
    expect(calculate("abs_neutrophils", { WBC: 8.2, NEUTP: 62 }, "F", 30).value).toBeCloseTo(5.084);
    expect(calculate("abs_basophils", { WBC: 8.2 }, "F", 30).note).toContain("basophil");
  });

  it("totals the differential once all five are typed", () => {
    expect(differentialTotal({ NEUTP: 62, LYMPHP: 30 })).toBeNull();
    expect(differentialTotal({ NEUTP: 62, LYMPHP: 30, MONOP: 5, EOSP: 2.5, BASOP: 0.5 })).toEqual({
      total: 100,
      off: false,
    });
    expect(differentialTotal({ NEUTP: 62, LYMPHP: 30, MONOP: 5, EOSP: 2.5, BASOP: 3 })).toEqual({
      total: 102.5,
      off: true,
    });
  });
});
