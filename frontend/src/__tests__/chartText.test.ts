import { describe, expect, it } from "vitest";
import { barText, trendText } from "../chartText";

describe("trendText", () => {
  it("gives each line's first and last known values", () => {
    const points = [
      { wave: "2026-01", value: null },
      { wave: "2026-02", value: 30 },
      { wave: "2026-03", value: 35.5 },
    ];
    expect(trendText("Line chart, NPS", [{ name: "Arden", points, unit: "%" }])).toBe(
      "Line chart, NPS. Arden: 30% in 2026-02, 35.5% in 2026-03.",
    );
  });

  it("copes with one point or none", () => {
    const one = [{ wave: "2026-01", value: 0 }];
    expect(trendText("Chart", [{ name: "A", points: one }, { name: "B", points: [] }])).toBe(
      "Chart. A: 0 in 2026-01. B: no data.",
    );
  });
});

describe("barText", () => {
  it("lists every bar", () => {
    expect(barText("Bar chart", [{ name: "18–24", value: "41%" }])).toBe("Bar chart. 18–24: 41%.");
  });
});
