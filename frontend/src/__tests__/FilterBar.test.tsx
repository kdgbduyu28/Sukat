import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FilterBar } from "../components/FilterBar";
import { EMPTY_FILTERS } from "../filters";
import type { Meta } from "../types";

const meta: Meta = {
  brands: [{ slug: "velora", name: "Velora" }],
  waves: ["2025-10", "2025-11", "2025-12", "2026-01"],
  age_bands: [],
  genders: [],
  regions: [],
  fuel_types: [],
};

describe("FilterBar month range", () => {
  it("can't produce a From month after the To month", () => {
    // Review finding #1: To=2025-11 then From=2025-12 used to send an
    // impossible range and break every panel.
    const onChange = vi.fn();
    render(<FilterBar meta={meta} filters={{ ...EMPTY_FILTERS, waveTo: "2025-11" }} onChange={onChange} />);
    fireEvent.change(screen.getByLabelText(/from/i), { target: { value: "2025-12" } });
    expect(onChange).not.toHaveBeenCalledWith(expect.objectContaining({ waveFrom: "2025-12" }));
  });

  it("only offers From months up to the chosen To month", () => {
    render(<FilterBar meta={meta} filters={{ ...EMPTY_FILTERS, waveTo: "2025-11" }} onChange={() => {}} />);
    const options = [...(screen.getByLabelText(/from/i) as HTMLSelectElement).options].map((o) => o.value);
    expect(options).toEqual(["", "2025-10", "2025-11"]);
  });
});
