import { describe, expect, it } from "vitest";

import { formatAge, formatPhone, fullName, labToday } from "./patients";

describe("patient formatting", () => {
  it.each([
    ["1990-04-12", "2026-12-02", "36 y"],
    ["1990-12-03", "2026-12-02", "35 y"], // birthday tomorrow
    ["2025-06-02", "2026-12-02", "18 mo"], // under 2: months are clearer
    ["2026-11-22", "2026-12-02", "10 d"],
    ["2026-10-31", "2026-12-02", "1 mo"],
  ])("born %s, on %s: %s", (dob, today, age) => {
    expect(formatAge(dob, today)).toBe(age);
  });

  it("shows Nigerian phones the familiar way", () => {
    expect(formatPhone("2348031234567")).toBe("0803 123 4567");
    expect(formatPhone("447700900123")).toBe("+447700900123");
    expect(formatPhone(null)).toBe("");
  });

  it("uses the lab's today, not the device's", () => {
    // 23:30 in London on 1 Dec is already 00:30 on 2 Dec in Lagos.
    expect(labToday("Africa/Lagos", new Date("2026-12-01T23:30:00Z"))).toBe("2026-12-02");
  });

  it("writes the surname first, in capitals, as lab forms do", () => {
    expect(fullName({ surname: "Eze", other_names: "Chidinma Grace" })).toBe("EZE, Chidinma Grace");
  });
});
