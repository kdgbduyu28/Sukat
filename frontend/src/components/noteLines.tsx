import { ReferenceLine } from "recharts";
import type { ChartTheme } from "../chartTheme";
import type { Annotation } from "../types";

/**
 * A dashed line on each month that has a note, labelled with a numbered
 * pin. The pins match the numbers in the Notes panel, so a chart stays
 * readable however long the notes are.
 *
 * Returned as an array (not a component) because Recharts only recognises
 * its own elements as direct children of a chart.
 */
export function noteLines(notes: Annotation[] | undefined, waves: string[], theme: ChartTheme) {
  if (!notes?.length) return null;
  const shown = new Set(waves); // a month outside the chart's range has no line
  const numbers = new Map<string, number[]>();
  notes.forEach((note, i) => {
    if (shown.has(note.wave)) numbers.set(note.wave, [...(numbers.get(note.wave) ?? []), i + 1]);
  });
  return [...numbers].map(([wave, pins]) => (
    <ReferenceLine
      key={`note-${wave}`}
      x={wave}
      stroke={theme.ink.muted}
      strokeDasharray="3 3"
      label={{ value: pins.join(","), position: "insideTopLeft", fontSize: 10, fill: theme.ink.secondary }}
    />
  ));
}

/** The key to the numbered note lines, for charts without a Notes panel beside them. */
export function NoteKey({ notes }: { notes: Annotation[] }) {
  if (!notes.length) return null;
  return (
    <ol className="muted mt-1 flex flex-wrap gap-x-4 text-xs">
      {notes.map((note, i) => (
        <li key={note.id}>
          <span className="font-semibold">{i + 1}</span> {note.wave}: {note.text}
        </li>
      ))}
    </ol>
  );
}
