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

describe("rolling average", () => {
  it("round-trips through the URL and doesn't count as a filter", async () => {
    const { countActive, filtersFromParams } = await import("../filters");
    const query = buildQuery({ ...EMPTY_FILTERS, rolling: 3 });
    expect(query).toBe("rolling=3");
    const back = filtersFromParams(new URLSearchParams(query));
    expect(back.rolling).toBe(3);
    expect(countActive(back)).toBe(0);
    expect(filtersFromParams(new URLSearchParams("rolling=7")).rolling).toBeUndefined();
  });
});

describe("command palette matching", () => {
  it("needs every word, anywhere, in any case", async () => {
    const { matches } = await import("../components/CommandPalette");
    const velora = { label: "Velora", hint: "Brand page", to: "/brands/velora" };
    expect(matches(velora, "vel brand")).toBe(true);
    expect(matches(velora, "VELORA")).toBe(true);
    expect(matches(velora, "vel saved")).toBe(false);
    expect(matches(velora, "")).toBe(true);
  });
});

describe("confidence level", () => {
  it("is left out at the default 95% and round-trips 90 and 99", async () => {
    const { confidenceOf, filtersFromParams } = await import("../filters");
    expect(buildQuery({ ...EMPTY_FILTERS, confidence: 99 })).toBe("confidence=99");
    expect(filtersFromParams(new URLSearchParams("confidence=90")).confidence).toBe(90);
    expect(filtersFromParams(new URLSearchParams("confidence=80")).confidence).toBeUndefined();
    expect(confidenceOf(new URLSearchParams(""))).toBe(95);
  });
});
