import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useCallback, useEffect, useMemo, useState } from "react";
import { apiGet, apiSend } from "./api";
import { useAuth } from "./auth";
import { CLEARED_FILTER_PARAMS, confidenceOf, filterParams, filtersFromParams } from "./filters";
import { useLocation, useSetParams } from "./router";
import type { Annotation, Filters, Me, Meta, Notifications, Option, SavedView } from "./types";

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

export function useMe() {
  return useApi<Me>("/api/me/");
}

const VIEWS = "/api/views/";

/** The signed-in user's saved views, plus save / rename / delete. */
export function useSavedViews() {
  const { token } = useAuth();
  const queryClient = useQueryClient();
  const list = useApi<SavedView[]>(VIEWS);
  const refresh = () => queryClient.invalidateQueries({ queryKey: [VIEWS] });
  const save = useMutation({
    mutationFn: (view: { name: string; path: string; query: string }) => apiSend<SavedView>("POST", VIEWS, token!, view),
    onSuccess: refresh,
  });
  const rename = useMutation({
    mutationFn: ({ id, name }: { id: number; name: string }) => apiSend<SavedView>("PATCH", `${VIEWS}${id}/`, token!, { name }),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: number) => apiSend("DELETE", `${VIEWS}${id}/`, token!),
    onSuccess: refresh,
  });
  return { list, save, rename, remove };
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

const WATCHLIST = "/api/watchlist/";
const NOTIFICATIONS = "/api/notifications/";

/** Brands you watch, plus watch / unwatch. Watching can create an alert at once. */
export function useWatchlist() {
  const { token } = useAuth();
  const queryClient = useQueryClient();
  const list = useApi<{ brands: string[] }>(WATCHLIST);
  const refresh = () => {
    queryClient.invalidateQueries({ queryKey: [WATCHLIST] });
    queryClient.invalidateQueries({ queryKey: [NOTIFICATIONS] });
  };
  const watch = useMutation({
    mutationFn: (brand: string) => apiSend("POST", WATCHLIST, token!, { brand }),
    onSuccess: refresh,
  });
  const unwatch = useMutation({
    mutationFn: (brand: string) => apiSend("DELETE", `${WATCHLIST}${brand}/`, token!),
    onSuccess: refresh,
  });
  return { brands: list.data?.brands ?? [], watch, unwatch };
}

/** Your alerts, checked once a minute, plus "mark all read". */
export function useNotifications() {
  const { token } = useAuth();
  const queryClient = useQueryClient();
  const list = useQuery({
    queryKey: [NOTIFICATIONS, token],
    queryFn: () => apiGet<Notifications>(NOTIFICATIONS, token!),
    enabled: Boolean(token),
    refetchInterval: 60_000,
  });
  const markRead = useMutation({
    mutationFn: () => apiSend<Notifications>("POST", `${NOTIFICATIONS}read/`, token!),
    onSuccess: (data) => queryClient.setQueryData([NOTIFICATIONS, token], data),
  });
  return { list, markRead };
}

const ANNOTATIONS = "/api/annotations/";

/** Your notes for one brand page (its own plus market-wide ones), with add / delete. */
export function useAnnotations(brand: string) {
  const { token } = useAuth();
  const queryClient = useQueryClient();
  const list = useApi<Annotation[]>(`${ANNOTATIONS}?brand=${brand}`);
  // Every brand page's list includes market-wide notes, so refresh them all.
  const refresh = () =>
    queryClient.invalidateQueries({ predicate: (q) => String(q.queryKey[0]).startsWith(ANNOTATIONS) });
  const add = useMutation({
    mutationFn: (note: { wave: string; text: string; brand: string | null }) =>
      apiSend<Annotation>("POST", ANNOTATIONS, token!, note),
    onSuccess: refresh,
  });
  const remove = useMutation({
    mutationFn: (id: number) => apiSend("DELETE", `${ANNOTATIONS}${id}/`, token!),
    onSuccess: refresh,
  });
  return { notes: list.data ?? [], add, remove };
}

/** Your market-wide notes (no brand), for charts that show several brands. */
export function useMarketNotes(): Annotation[] {
  const list = useApi<Annotation[]>(ANNOTATIONS);
  return useMemo(() => (list.data ?? []).filter((note) => note.brand === null), [list.data]);
}

/** The confidence level in use, for labels such as "significant (95%)". */
export function useConfidence(): number {
  const { params } = useLocation();
  return confidenceOf(params);
}
