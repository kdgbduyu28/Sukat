// Shapes of the Sukat API's responses. They mirror backend/survey/metrics.py.

export type Source = "raw" | "summary";

export interface Filters {
  waveFrom?: string; // "YYYY-MM"
  waveTo?: string;
  ageBands: string[];
  genders: string[];
  regions: string[];
  fuelTypes: string[];
  currentBrands: string[]; // people who drive these brands
  weighted?: boolean; // count people by survey weight (how, not who)
  rolling?: 3; // trends pool 3 months per point (how, not who)
  confidence?: 90 | 99; // significance level; 95 when unset
}

export interface EnvelopeMeta {
  n: number;
  low_base: boolean;
  source: Source;
  weighted?: boolean;
  cached?: boolean;
  query_ms: number;
}

export interface Envelope<T> {
  data: T[];
  meta: EnvelopeMeta;
}

export interface Option {
  value: string;
  label: string;
}

export interface Meta {
  brands: { slug: string; name: string }[];
  waves: string[];
  age_bands: Option[];
  genders: Option[];
  regions: Option[];
  fuel_types: Option[];
}

/** How a point moved since the previous month, and whether that's a real change. */
export interface Change {
  change?: number | null;
  significant?: boolean;
  vs_wave?: string | null;
}

export interface NpsTrendRow extends Change {
  wave: string;
  window_start?: string; // first month pooled into the point (= wave unless rolling)
  moe?: number | null; // 95% margin of error, ± NPS points
  brand: string;
  nps: number | null;
  n: number;
  low_base: boolean;
}

export interface FunnelRow {
  brand: string;
  name: string;
  shown: number;
  considered?: number;
  aware_pct: number;
  considered_pct: number;
  preferred_pct: number;
}

export interface BreakdownRow {
  segment: string;
  value: number | null;
  n: number;
  low_base: boolean;
}

export interface RespondentRow {
  id: number;
  wave: string;
  age_band: string;
  gender: string;
  region: string;
  fuel_type: string;
  current_brand: string;
  nps: number;
  satisfaction: number;
}

export interface CursorPage<T> {
  next: string | null;
  previous: string | null;
  results: T[];
}

export interface BrandNpsRow {
  brand: string;
  name: string;
  nps: number | null;
  n: number;
  promoters: number;
  detractors: number;
  low_base: boolean;
}

export interface FunnelTrendRow extends Change {
  wave: string;
  window_start?: string;
  considered_moe?: number | null; // ± percentage points
  shown: number;
  aware_pct: number;
  considered_pct: number;
  preferred_pct: number;
  low_base: boolean;
}

export interface ProfileRow {
  dimension: "age_band" | "gender" | "region" | "fuel_type";
  segment: string;
  drivers_pct: number;
  market_pct: number;
  n: number;
}

export interface BrandPage {
  brand: { slug: string; name: string };
  funnel_trend: Envelope<FunnelTrendRow>;
  nps_trend: Envelope<NpsTrendRow>;
  profile: Envelope<ProfileRow>;
  owners: Envelope<OwnerRow>;
  rank: { nps: number | null; consideration: number | null; of: number };
}

export interface GroupValues {
  considered_pct: number;
  shown: number;
  nps: number | null;
  n: number;
}

export interface CompareRow {
  brand: string;
  name: string;
  a: GroupValues;
  b: GroupValues;
  consider_diff: number;
  consider_significant: boolean;
  nps_diff: number | null;
  nps_significant: boolean;
}

export interface CompareResponse {
  data: CompareRow[];
  meta: { a: EnvelopeMeta; b: EnvelopeMeta };
}

export interface SavedView {
  id: number;
  name: string;
  path: string;
  query: string;
  created_at: string;
  updated_at: string;
}

export interface Me {
  username: string;
  visitor: boolean;
  expires_at: string | null;
}

export interface OwnerRow {
  group: "drivers" | "market";
  n: number;
  nps: number | null;
  promoters_pct: number;
  passives_pct: number;
  detractors_pct: number;
  satisfaction: number | null;
  in_market_pct: number;
  low_base: boolean;
}

export type Significance = "higher" | "lower" | null;

export interface CrosstabCell {
  row: string;
  col: string;
  value: number | null;
  n: number;
  low_base: boolean;
  sig: Significance;
}

export interface CrosstabMargin {
  value: string;
  total: number | null;
  n: number;
  low_base: boolean;
  sig: Significance;
}

export interface Crosstab {
  rows: Option[];
  cols: Option[];
  cells: CrosstabCell[];
  row_totals: CrosstabMargin[];
  col_totals: CrosstabMargin[];
  total: { value: number | null; n: number };
  meta: EnvelopeMeta;
}

export interface Movers {
  latest: string | null;
  previous: string | null;
  data: CompareRow[]; // a = latest month, b = previous month
  meta: EnvelopeMeta;
}

export interface AppNotification {
  id: number;
  brand: string;
  brand_name: string;
  wave: string;
  kind: "consideration" | "nps";
  change: number;
  value: number | null;
  read: boolean;
  created_at: string;
}

export interface Notifications {
  unread: number;
  items: AppNotification[];
}

export interface Audience {
  n: number;
  share_pct: number;
  people: number;
  population: number;
}

export interface SwitchingCell {
  current: string; // brand they drive
  preferred: string; // brand they'd choose next
  value: number | null; // % of those shown it
  n: number;
  low_base: boolean;
  sig: Significance;
}

export interface Switching {
  brands: { slug: string; name: string }[];
  cells: SwitchingCell[];
  market: { brand: string; value: number | null; n: number }[];
  loyalty: { brand: string; value: number | null; owners: number }[];
  meta: EnvelopeMeta;
}

/** A note pinned to a survey month; brand null = shown on every brand page. */
export interface Annotation {
  id: number;
  brand: string | null;
  wave: string;
  text: string;
  created_at: string;
}

export interface WaveBase {
  wave: string;
  n: number;
  ratings: number;
  effective_base: number;
  efficiency_pct: number;
}

export interface Insight {
  kind: "change" | "trend" | "segment";
  brand: string;
  name: string;
  text: string;
  size: number; // points
  metric?: "consideration" | "nps";
  direction?: "up" | "down";
  dimension?: string;
  segment?: string;
}

export interface Insights {
  latest: string | null;
  items: Insight[];
  meta: EnvelopeMeta;
}

export interface VerbatimTheme {
  theme: string;
  label: string;
  n: number;
  pct: number;
  nps: number | null; // of the people who wrote them
}

export interface Verbatim {
  id: number;
  text: string;
  theme: string;
  nps: number;
  brand: string;
  brand_name: string;
  wave: string;
  age_band: string;
  gender: string;
  region: string;
  fuel_type: string;
}

export interface Verbatims {
  themes: VerbatimTheme[];
  items: Verbatim[];
  total: number;
  matching: number;
  meta: EnvelopeMeta;
}

export interface ShareRow extends Change {
  wave: string;
  value: string; // brand slug or fuel type
  share_pct: number;
  n: number;
}

export interface SampleBalanceRow {
  dimension: "age_band" | "gender" | "region";
  value: string;
  label: string;
  sample_pct: number;
  weighted_pct: number;
  target_pct: number;
  n: number;
}

export interface SampleBalance {
  wave: string | null;
  rows: SampleBalanceRow[];
  n: number;
}

export interface SampleSize {
  needed: number | null;
  needed_weighted: number | null;
  detectable: number | null;
  efficiency: number;
  curve: { n: number; detectable: number | null }[];
}

export interface SystemStatus {
  database: { size_bytes: number; postgres: string; engine: string };
  tables: { table: string; label: string; rows: number; size_bytes: number }[];
  data: { waves: number; latest_wave: string | null; respondents: number };
  summaries: { version: number; built_at: string | null; respondent_rows: number; rating_rows: number };
  imports: { month: string; status: string; rows: number; seconds: number; created_at: string }[];
  cache: { hits: number; misses: number; not_modified: number; hit_rate_pct: number | null; backend: string };
}
