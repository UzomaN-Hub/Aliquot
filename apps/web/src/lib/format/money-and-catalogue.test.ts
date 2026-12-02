import { describe, expect, it } from "vitest";

import { formatAgeBand, formatTat, splitAge, toDays } from "./catalogue";
import { formatKobo, koboToNairaInput, nairaToKobo } from "./money";

describe("money (whole kobo)", () => {
  it("shows naira", () => {
    expect(formatKobo(250000)).toBe("₦2,500");
    expect(formatKobo(250050)).toBe("₦2,500.50");
  });

  it.each([
    ["2500", 250000],
    ["2,500", 250000],
    ["₦2,500.5", 250050],
    ["0.29", 29], // no floating-point drift
    ["  1500 ", 150000],
  ])("reads %s as %i kobo", (typed, kobo) => {
    expect(nairaToKobo(typed)).toBe(kobo);
  });

  it.each(["", "abc", "-5", "1.234", "12e3"])("refuses %j", (typed) => {
    expect(nairaToKobo(typed)).toBeNull();
  });

  it("round-trips through the form field", () => {
    expect(koboToNairaInput(250050)).toBe("2500.50");
    expect(nairaToKobo(koboToNairaInput(250050))).toBe(250050);
  });
});

describe("catalogue numbers", () => {
  it.each([
    [45, "45 min"],
    [60, "1 h"],
    [90, "1 h 30 min"],
    [240, "4 h"],
    [2880, "2 days"],
  ])("turnaround %i → %s", (minutes, text) => {
    expect(formatTat(minutes)).toBe(text);
  });

  it("splits ages into the largest whole unit and back", () => {
    expect(splitAge(6570)).toEqual({ value: 18, unit: "years" });
    expect(splitAge(90)).toEqual({ value: 3, unit: "months" });
    expect(splitAge(7)).toEqual({ value: 7, unit: "days" });
    expect(toDays(18, "years")).toBe(6570);
  });

  it("describes age bands", () => {
    expect(formatAgeBand(6570, null)).toBe("18 y and over");
    expect(formatAgeBand(0, 365)).toBe("Under 1 y");
    expect(formatAgeBand(365, 6570)).toBe("1 y to under 18 y");
    expect(formatAgeBand(0, null)).toBe("All ages");
  });
});
