import type { Filters, Meta } from "./types";

export const EMPTY_FILTERS: Filters = {
  ageBands: [],
  genders: [],
  regions: [],
  fuelTypes: [],
  currentBrands: [],
};

// Front-end names → query parameter names. The page URL and the API use the
// same names, so the dashboard's address bar is also its API query.
const LIST_PARAMS: [keyof Filters, string][] = [
  ["ageBands", "age_band"],
  ["genders", "gender"],
  ["regions", "region"],
  ["fuelTypes", "fuel_type"],
  ["currentBrands", "current_brand"],
];
export const FILTER_PARAM_NAMES = ["wave_from", "wave_to", "weighted", "rolling", "confidence", ...LIST_PARAMS.map(([, param]) => param)];

/** Turn filters (plus any endpoint-specific params) into a query string. */
export function buildQuery(filters: Filters, extra: Record<string, string | undefined> = {}): string {
  const params = new URLSearchParams(filterParams(filters));
  for (const [key, value] of Object.entries(extra)) {
    if (value !== undefined && value !== "") params.set(key, value);
  }
  return params.toString();
}

/** Filters as query parameters; empty filters map to undefined (removed). */
export function filterParams(filters: Filters): Record<string, string> {
  const params: Record<string, string | undefined> = {
    wave_from: filters.waveFrom,
    wave_to: filters.waveTo,
    weighted: filters.weighted ? "true" : undefined,
    rolling: filters.rolling ? String(filters.rolling) : undefined,
    confidence: filters.confidence ? String(filters.confidence) : undefined,
  };
  for (const [key, param] of LIST_PARAMS) {
    const values = filters[key] as string[];
    params[param] = values.length ? values.join(",") : undefined;
  }
  // Drop the undefined ones so callers building a fresh query don't send "undefined".
  return Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined)) as Record<string, string>;
}

/** Every filter parameter set to undefined: spread before filterParams() to clear old ones. */
export const CLEARED_FILTER_PARAMS: Record<string, undefined> = Object.fromEntries(
  FILTER_PARAM_NAMES.map((name) => [name, undefined]),
);

/**
 * Read filters back from a query string. Anything the API wouldn't accept
 * (a hand-edited or out-of-date link) is dropped, so a bad link shows the
 * closest valid view instead of a page of errors.
 */
export function filtersFromParams(params: URLSearchParams, meta?: Meta): Filters {
  const allowed: Record<string, string[]> | undefined = meta && {
    age_band: meta.age_bands.map((o) => o.value),
    gender: meta.genders.map((o) => o.value),
    region: meta.regions.map((o) => o.value),
    fuel_type: meta.fuel_types.map((o) => o.value),
    current_brand: meta.brands.map((b) => b.slug),
  };
  const list = (param: string) => {
    const values = (params.get(param) ?? "").split(",").filter(Boolean);
    const ok = allowed?.[param];
    return [...new Set(ok ? values.filter((v) => ok.includes(v)) : values)];
  };
  const month = (param: string) => {
    const value = params.get(param) ?? undefined;
    if (!value || !/^\d{4}-\d{2}$/.test(value)) return undefined;
    return meta && !meta.waves.includes(value) ? undefined : value;
  };
  let waveFrom = month("wave_from");
  let waveTo = month("wave_to");
  if (waveFrom && waveTo && waveFrom > waveTo) [waveFrom, waveTo] = [undefined, undefined];
  const weighted = ["true", "1"].includes(params.get("weighted") ?? "") || undefined;
  const rolling = params.get("rolling") === "3" ? 3 : undefined;
  const level = params.get("confidence");
  const confidence = level === "90" ? 90 : level === "99" ? 99 : undefined;
  const filters: Filters = { ...EMPTY_FILTERS, waveFrom, waveTo, weighted, rolling, confidence };
  for (const [key, param] of LIST_PARAMS) (filters[key] as string[]) = list(param);
  return filters;
}

/** How many filters narrow who's included (weighting and smoothing change how, so they don't count). */
export function countActive(filters: Filters): number {
  return (
    (filters.waveFrom ? 1 : 0) +
    (filters.waveTo ? 1 : 0) +
    LIST_PARAMS.reduce((sum, [key]) => sum + (filters[key] as string[]).length, 0)
  );
}

/** The confidence level the page is using (95 unless the URL says otherwise). */
export function confidenceOf(params: URLSearchParams): number {
  const level = params.get("confidence");
  return level === "90" ? 90 : level === "99" ? 99 : 95;
}
