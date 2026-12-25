import { useDark } from "./theme";

// Chart colours from a validated palette (checked for colour-blind separation).
// Series colours are assigned in this fixed order, never cycled.
export const SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100", "#e87ba4"];
// Each series also has its own dash, so lines can be told apart without colour.
export const DASHES = [undefined, "7 4", "2 3", "11 4 2 4", "5 2"];
// Dark backgrounds need slightly lighter steps of the same hues.
const SERIES_DARK = ["#5b9be6", "#f08458", "#3cc893", "#f2b733", "#ee98b9"];

const LIGHT = {
  series: SERIES,
  // Funnel stages are one ordered measure, so they use light → dark steps of one hue.
  funnel: { aware: "#86b6ef", considered: "#2a78d6", preferred: "#104281" },
  ink: { primary: "#0b0b0b", secondary: "#52514e", muted: "#6b6963" },
  grid: "#e1e0d9",
  axis: "#c3c2b7",
  lowBase: "#c3c2b7",
  surface: "#ffffff",
  up: "#0f8a5f",
  down: "#c2410c",
};

const DARK: typeof LIGHT = {
  series: SERIES_DARK,
  funnel: { aware: "#5d7fa8", considered: "#4b95e8", preferred: "#b4d4f7" },
  ink: { primary: "#f1f0ea", secondary: "#b9b8b0", muted: "#8f8e86" },
  grid: "#2f2f33",
  axis: "#4a4a50",
  lowBase: "#55555c",
  surface: "#18181b",
  up: "#3cc893",
  down: "#f08458",
};

export type ChartTheme = typeof LIGHT;

/** The dash that goes with a series colour (solid for anything else). */
export function dashOf(theme: { series: string[] }, color: string): string | undefined {
  return DASHES[theme.series.indexOf(color)];
}

/** The chart colours for the current light/dark mode. */
export function useChartTheme(): ChartTheme & {
  axisProps: { tick: { fill: string; fontSize: number }; axisLine: { stroke: string }; tickLine: false };
  tooltip: { contentStyle: React.CSSProperties; labelStyle: React.CSSProperties };
} {
  const theme = useDark() ? DARK : LIGHT;
  return {
    ...theme,
    axisProps: { tick: { fill: theme.ink.muted, fontSize: 12 }, axisLine: { stroke: theme.axis }, tickLine: false },
    tooltip: {
      contentStyle: {
        background: theme.surface,
        border: `1px solid ${theme.grid}`,
        borderRadius: 8,
        color: theme.ink.primary,
        fontSize: 12,
      },
      labelStyle: { color: theme.ink.secondary },
    },
  };
}
