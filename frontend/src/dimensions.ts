import type { Meta } from "./types";

/** The profile questions a chart can be split by. */
export const DIMENSIONS: { value: string; label: string; metaKey: keyof Meta }[] = [
  { value: "age_band", label: "Age", metaKey: "age_bands" },
  { value: "gender", label: "Gender", metaKey: "genders" },
  { value: "region", label: "Region", metaKey: "regions" },
  { value: "fuel_type", label: "Fuel type", metaKey: "fuel_types" },
];
