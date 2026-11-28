import { describe, expect, it } from "vitest";
import { pivotTrend } from "../components/NpsTrendChart";

describe("pivotTrend", () => {
  it("keeps each point's low-base flag next to its value (finding #4)", () => {
    const rows = pivotTrend([
      { wave: "2025-01", brand: "velora", nps: 12.5, n: 300, low_base: false },
      { wave: "2025-01", brand: "arden", nps: -40, n: 7, low_base: true },
    ]);
    expect(rows).toEqual([{ wave: "2025-01", velora: 12.5, velora__low: false, arden: -40, arden__low: true }]);
  });
});
