import { useId, useRef, useState } from "react";
import { buildQuery, countActive, EMPTY_FILTERS } from "../filters";
import { useApi, useDebounced } from "../hooks";
import type { Audience, Filters, Meta, Option } from "../types";

interface Props {
  meta: Meta;
  filters: Filters;
  onChange: (filters: Filters) => void;
  /** Heading, e.g. "Group A" on the compare page. */
  title?: string;
  /** Start folded on every screen size (the compare page has two of these). */
  startClosed?: boolean;
  /** Show the weighting switch (the compare page has one for both groups instead). */
  showWeighting?: boolean;
  /** Show the 3-month average switch (pages with trend charts). */
  showRolling?: boolean;
}

type ListKey = "ageBands" | "genders" | "regions" | "fuelTypes" | "currentBrands";

function toggle(list: string[], value: string): string[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}

function ChipGroup({
  label,
  options,
  selected,
  onToggle,
}: {
  label: string;
  options: Option[];
  selected: string[];
  onToggle: (value: string) => void;
}) {
  return (
    <fieldset className="min-w-0">
      <legend className="muted mb-1 text-xs font-medium uppercase tracking-wide">
        {label}
        {selected.length > 0 && <span className="ml-1 text-indigo-600 dark:text-indigo-400">({selected.length})</span>}
      </legend>
      <div className="flex flex-wrap gap-1">
        {options.map((option) => {
          const on = selected.includes(option.value);
          return (
            <button
              key={option.value}
              type="button"
              aria-pressed={on}
              onClick={() => onToggle(option.value)}
              className={`chip ${on ? "chip-on" : "chip-off"}`}
            >
              {option.label}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

/** Who to include. On phones it folds away behind a "Filters" button. */
export function FilterBar({ meta, filters, onChange, title = "Filters", startClosed = false, showWeighting = true, showRolling = false }: Props) {
  const [open, setOpen] = useState(false);
  const bodyId = useId();
  const section = useRef<HTMLElement>(null);
  const set = (patch: Partial<Filters>) => onChange({ ...filters, ...patch });
  const toggleIn = (key: ListKey) => (value: string) => set({ [key]: toggle(filters[key], value) } as Partial<Filters>);
  const brandOptions = meta.brands.map((b) => ({ value: b.slug, label: b.name }));
  const active = countActive(filters);
  // Folded until opened: on phones always, on larger screens only if startClosed.
  const body = open ? "block" : startClosed ? "hidden" : "hidden md:block";

  return (
    <section ref={section} tabIndex={-1} aria-label={title} className="card outline-none focus-visible:outline-none print:hidden">
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className={`flex items-center gap-2 text-sm font-semibold ${startClosed ? "" : "md:hidden"}`}
          aria-expanded={open}
          aria-controls={bodyId}
        >
          <span aria-hidden>{open ? "▾" : "▸"}</span>
          {title}
          <ActiveCount n={active} />
        </button>
        {/* On larger screens the filters are always open, so there's nothing to press. */}
        {!startClosed && (
          <h2 className="hidden items-center gap-2 text-sm font-semibold md:flex">
            {title}
            <ActiveCount n={active} />
          </h2>
        )}
        <label className="muted text-xs font-medium uppercase tracking-wide">
          From
          <select
            className="select ml-2 normal-case"
            value={filters.waveFrom ?? ""}
            onChange={(e) => set({ waveFrom: e.target.value || undefined })}
          >
            <option value="">First wave</option>
            {/* Each list only offers months that keep From <= To, so the
                range can never be impossible. */}
            {meta.waves
              .filter((w) => !filters.waveTo || w <= filters.waveTo)
              .map((w) => (
                <option key={w}>{w}</option>
              ))}
          </select>
        </label>
        <label className="muted text-xs font-medium uppercase tracking-wide">
          To
          <select
            className="select ml-2 normal-case"
            value={filters.waveTo ?? ""}
            onChange={(e) => set({ waveTo: e.target.value || undefined })}
          >
            <option value="">Latest wave</option>
            {meta.waves
              .filter((w) => !filters.waveFrom || w >= filters.waveFrom)
              .map((w) => (
                <option key={w}>{w}</option>
              ))}
          </select>
        </label>
        {showWeighting && (
          <WeightingSwitch on={Boolean(filters.weighted)} onChange={(on) => set({ weighted: on || undefined })} />
        )}
        {showRolling && (
          <Switch
            on={filters.rolling === 3}
            onChange={(on) => set({ rolling: on ? 3 : undefined })}
            label="3-month average"
            title="Pool each point with the two months before it: three times the people, less noise. Changes are then tested against the three months before, which share no respondents."
          />
        )}
        {showWeighting && (
          <ConfidenceSelect value={filters.confidence ?? 95} onChange={(level) => set({ confidence: level === 95 ? undefined : level })} />
        )}
        {active > 0 && (
          <button
            type="button"
            onClick={() => {
              onChange({ ...EMPTY_FILTERS, weighted: filters.weighted, rolling: filters.rolling, confidence: filters.confidence });
              section.current?.focus({ preventScroll: true }); // this button is about to go
            }}
            className="link ml-auto text-sm"
          >
            Clear all
          </button>
        )}
      </div>
      {showWeighting && active > 0 && <AudienceLine filters={filters} />}
      <div id={bodyId} className={`${body} mt-3 space-y-3`}>
        <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
          <ChipGroup label="Age" options={meta.age_bands} selected={filters.ageBands} onToggle={toggleIn("ageBands")} />
          <ChipGroup label="Gender" options={meta.genders} selected={filters.genders} onToggle={toggleIn("genders")} />
          <ChipGroup label="Fuel type" options={meta.fuel_types} selected={filters.fuelTypes} onToggle={toggleIn("fuelTypes")} />
          <ChipGroup label="Region" options={meta.regions} selected={filters.regions} onToggle={toggleIn("regions")} />
        </div>
        <ChipGroup
          label="Currently drives"
          options={brandOptions}
          selected={filters.currentBrands}
          onToggle={toggleIn("currentBrands")}
        />
      </div>
    </section>
  );
}

function ActiveCount({ n }: { n: number }) {
  if (n === 0) return null;
  return (
    <span className="rounded-full bg-indigo-600 px-2 text-xs text-white">
      {n}
      <span className="sr-only"> active</span>
    </span>
  );
}

/** Count people as they are, or weighted to match the UK population. */
export function WeightingSwitch({ on, onChange }: { on: boolean; onChange: (on: boolean) => void }) {
  return (
    <Switch
      on={on}
      onChange={onChange}
      label="Weighted to UK"
      title="Weighted: each respondent counts more or less so the sample matches the UK by age, gender and region. Significance tests then use the smaller effective base."
    />
  );
}

function Switch({ on, onChange, label, title }: { on: boolean; onChange: (on: boolean) => void; label: string; title: string }) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-sm" title={title}>
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={label}
        onClick={() => onChange(!on)}
        className={`relative h-5 w-9 rounded-full transition-colors ${on ? "bg-indigo-600 dark:bg-indigo-500" : "bg-slate-300 dark:bg-zinc-700"}`}
      >
        <span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition-all ${on ? "left-[18px]" : "left-0.5"}`} />
      </button>
      <span>{label}</span>
    </label>
  );
}

/** "About 2.4M UK motorists": the filtered group's weighted share of everyone. */
function AudienceLine({ filters }: { filters: Filters }) {
  const query = useDebounced(buildQuery({ ...filters, weighted: undefined, rolling: undefined, confidence: undefined }), 400);
  const audience = useApi<Audience>(`/api/audience/?${query}`);
  if (!audience.data) return null;
  const { n, share_pct, people, population } = audience.data;
  const millions = (value: number) =>
    value >= 1_000_000 ? `${(value / 1_000_000).toFixed(1)}M` : `${Math.round(value / 1000)}k`;
  return (
    <p
      role="status"
      className="muted mt-2 text-xs"
      title={`Weighted share of everyone surveyed in the same months, applied to an illustrative ${millions(population)} UK motorists.`}
    >
      {n.toLocaleString()} people in the sample · {share_pct}% of motorists · about{" "}
      <span className="font-medium text-slate-700 dark:text-zinc-200">{millions(people)} UK motorists</span>
    </p>
  );
}

/** How sure a difference must be before it's marked: 90, 95 (the default) or 99%. */
export function ConfidenceSelect({ value, onChange }: { value: number; onChange: (level: 90 | 95 | 99) => void }) {
  return (
    <label
      className="muted flex items-center gap-1 text-xs"
      title="Significance marks and margins of error use this level. 90% marks more differences, with more false alarms; 99% marks fewer."
    >
      Confidence
      <select className="select" value={value} onChange={(e) => onChange(Number(e.target.value) as 90 | 95 | 99)}>
        <option value={90}>90%</option>
        <option value={95}>95%</option>
        <option value={99}>99%</option>
      </select>
    </label>
  );
}
