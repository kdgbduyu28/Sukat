import { useState } from "react";
import { countActive, EMPTY_FILTERS } from "../filters";
import type { Filters, Meta, Option } from "../types";

interface Props {
  meta: Meta;
  filters: Filters;
  onChange: (filters: Filters) => void;
  /** Heading, e.g. "Group A" on the compare page. */
  title?: string;
  /** Start folded on every screen size (the compare page has two of these). */
  startClosed?: boolean;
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
export function FilterBar({ meta, filters, onChange, title = "Filters", startClosed = false }: Props) {
  const [open, setOpen] = useState(false);
  const set = (patch: Partial<Filters>) => onChange({ ...filters, ...patch });
  const toggleIn = (key: ListKey) => (value: string) => set({ [key]: toggle(filters[key], value) } as Partial<Filters>);
  const brandOptions = meta.brands.map((b) => ({ value: b.slug, label: b.name }));
  const active = countActive(filters);
  // Folded until opened: on phones always, on larger screens only if startClosed.
  const body = open ? "block" : startClosed ? "hidden" : "hidden md:block";

  return (
    <section className="card">
      <div className="flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className={`flex items-center gap-2 text-sm font-semibold ${startClosed ? "" : "md:pointer-events-none"}`}
          aria-expanded={open}
        >
          <span className={startClosed ? "" : "md:hidden"} aria-hidden>{open ? "▾" : "▸"}</span>
          {title}
          {active > 0 && (
            <span className="rounded-full bg-indigo-600 px-2 text-xs text-white dark:bg-indigo-500">{active}</span>
          )}
        </button>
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
        {active > 0 && (
          <button type="button" onClick={() => onChange(EMPTY_FILTERS)} className="link ml-auto text-sm">
            Clear all
          </button>
        )}
      </div>
      <div className={`${body} mt-3 space-y-3`}>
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
