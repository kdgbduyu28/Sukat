import { describe, expect, it } from "vitest";
import { buildQuery, EMPTY_FILTERS } from "../filters";

describe("buildQuery", () => {
  it("maps filters to the API's snake_case params and joins lists", () => {
    const query = buildQuery({ ...EMPTY_FILTERS, ageBands: ["18-24", "25-34"], waveFrom: "2025-01" });
    const params = new URLSearchParams(query);
    expect(params.get("wave_from")).toBe("2025-01");
    expect(params.get("age_band")).toBe("18-24,25-34");
  });

  it("leaves out empty filters", () => {
    expect(buildQuery(EMPTY_FILTERS)).toBe("");
  });

  it("adds extra params and skips undefined ones", () => {
    const params = new URLSearchParams(
      buildQuery({ ...EMPTY_FILTERS, currentBrands: ["velora"] }, { source: "raw", brand: undefined }),
    );
    expect(params.get("current_brand")).toBe("velora");
    expect(params.get("source")).toBe("raw");
    expect(params.has("brand")).toBe(false);
  });
});
