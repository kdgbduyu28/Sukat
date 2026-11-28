import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState } from "react";
import { apiGet } from "./api";
import { useAuth } from "./auth";
import { CLEARED_FILTER_PARAMS, filterParams, filtersFromParams } from "./filters";
import { useLocation, useSetParams } from "./router";
import type { Filters, Meta, Option } from "./types";

/** GET an API path with the signed-in user's token, cached by React Query. */
export function useApi<T>(path: string | null) {
  const { token } = useAuth();
  return useQuery({
    queryKey: [path, token],
    queryFn: () => apiGet<T>(path!, token!),
    enabled: Boolean(path && token),
    // Keep showing the last chart while the next filter's data loads,
    // instead of flashing an empty panel.
    placeholderData: keepPreviousData,
  });
}

export function useMeta() {
  return useApi<Meta>("/api/meta/");
}

/** The value, but only after it has stopped changing for `ms` milliseconds. */
export function useDebounced<T>(value: T, ms = 250): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setDebounced(value), ms);
    return () => clearTimeout(timer);
  }, [value, ms]);
  return debounced;
}

/** Filters read from, and written to, the page's address. */
export function useUrlFilters(meta?: Meta): [Filters, (filters: Filters) => void] {
  const { params } = useLocation();
  const setParams = useSetParams();
  const search = params.toString();
  // Re-parse only when the address changes, so the object stays stable.
  const filters = useMemo(() => filtersFromParams(new URLSearchParams(search), meta), [search, meta]);
  const setFilters = useCallback(
    (next: Filters) => setParams({ ...CLEARED_FILTER_PARAMS, ...filterParams(next) }),
    [setParams],
  );
  return [filters, setFilters];
}

export type LabelFn = (field: string, value: string) => string;

/** value → label lookups ("north_east" → "North East") from the API's options. */
export function useLabels(meta?: Meta): { label: LabelFn; brandName: (slug: string) => string } {
  return useMemo(() => {
    const map = new Map<string, Map<string, string>>();
    if (meta) {
      const add = (key: string, options: Option[]) => map.set(key, new Map(options.map((o) => [o.value, o.label])));
      add("age_bands", meta.age_bands);
      add("genders", meta.genders);
      add("regions", meta.regions);
      add("fuel_types", meta.fuel_types);
      add("brands", meta.brands.map((b) => ({ value: b.slug, label: b.name })));
    }
    const label: LabelFn = (field, value) => map.get(field)?.get(value) ?? value;
    return { label, brandName: (slug: string) => label("brands", slug) };
  }, [meta]);
}
