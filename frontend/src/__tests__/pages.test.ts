import { describe, expect, it } from "vitest";
import { pageTitle } from "../pages";
import type { Meta } from "../types";

const meta: Meta = {
  brands: [{ slug: "velora", name: "Velora" }],
  waves: [], age_bands: [], genders: [], regions: [], fuel_types: [],
};

describe("pageTitle", () => {
  it("names pages, with or without a trailing slash", () => {
    expect(pageTitle("/")).toBe("Dashboard");
    expect(pageTitle("/brands/")).toBe("Brands");
    expect(pageTitle("/nowhere")).toBe("Page not found");
  });

  it("names a brand page after the brand", () => {
    expect(pageTitle("/brands/velora", meta)).toBe("Velora");
    expect(pageTitle("/brands/nope", meta)).toBe("Brand not found");
    expect(pageTitle("/brands/velora")).toBe("Brand");
  });
});
