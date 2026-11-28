import { describe, expect, it } from "vitest";
import { buildQuery, countActive, EMPTY_FILTERS, filtersFromParams } from "../filters";
import type { Meta } from "../types";

const meta: Meta = {
  brands: [{ slug: "velora", name: "Velora" }, { slug: "arden", name: "Arden" }],
  waves: ["2025-11", "2025-12", "2026-01"],
  age_bands: [{ value: "18-24", label: "18–24" }, { value: "65+", label: "65+" }],
  genders: [{ value: "female", label: "Female" }],
  regions: [{ value: "london", label: "London" }],
  fuel_types: [{ value: "electric", label: "Electric" }],
};

describe("filters in the URL", () => {
  it("round-trips through a query string", () => {
    const filters = { ...EMPTY_FILTERS, waveFrom: "2025-12", ageBands: ["18-24", "65+"], currentBrands: ["velora"] };
    expect(filtersFromParams(new URLSearchParams(buildQuery(filters)), meta)).toEqual(filters);
  });

  it("drops values the API wouldn't accept", () => {
    const params = new URLSearchParams("age_band=18-24,nonsense&region=atlantis&current_brand=velora,velora");
    const filters = filtersFromParams(params, meta);
    expect(filters.ageBands).toEqual(["18-24"]);
    expect(filters.regions).toEqual([]);
    expect(filters.currentBrands).toEqual(["velora"]);
  });

  it("drops months outside the survey and impossible ranges", () => {
    expect(filtersFromParams(new URLSearchParams("wave_from=2099-01"), meta).waveFrom).toBeUndefined();
    expect(filtersFromParams(new URLSearchParams("wave_from=june"), meta).waveFrom).toBeUndefined();
    const backwards = filtersFromParams(new URLSearchParams("wave_from=2026-01&wave_to=2025-11"), meta);
    expect([backwards.waveFrom, backwards.waveTo]).toEqual([undefined, undefined]);
  });

  it("keeps a + inside a value (65+) through encoding", () => {
    const query = buildQuery({ ...EMPTY_FILTERS, ageBands: ["65+"] });
    expect(filtersFromParams(new URLSearchParams(query), meta).ageBands).toEqual(["65+"]);
  });

  it("keeps the weighting switch in the URL, without counting it as a filter", () => {
    const filters = { ...EMPTY_FILTERS, weighted: true, regions: ["london"] };
    const query = buildQuery(filters);
    expect(new URLSearchParams(query).get("weighted")).toBe("true");
    expect(filtersFromParams(new URLSearchParams(query), meta)).toEqual(filters);
    expect(countActive(filters)).toBe(1);
  });
});
