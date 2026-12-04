import { describe, expect, it } from "vitest";

import { formatBenchTime } from "./dates";

describe("formatBenchTime", () => {
  const now = new Date("2026-12-05T10:00:00Z"); // 11:00 in Lagos

  it("shows only the time for the lab's today", () => {
    expect(formatBenchTime("2026-12-05T08:30:00Z", "Africa/Lagos", now)).toBe("09:30");
  });

  it("adds the day for any other day, so yesterday is never read as today", () => {
    expect(formatBenchTime("2026-12-04T22:42:00Z", "Africa/Lagos", now)).toBe("4 Dec 23:42");
  });

  it("uses the lab's day, not UTC's: 23:30 UTC is already tomorrow in Lagos", () => {
    const lateUtc = new Date("2026-12-04T23:30:00Z"); // 00:30 on 5 Dec in Lagos
    expect(formatBenchTime("2026-12-04T23:10:00Z", "Africa/Lagos", lateUtc)).toBe("00:10");
  });
});
