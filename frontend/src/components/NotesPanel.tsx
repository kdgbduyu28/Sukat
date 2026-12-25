import { useRef, useState, type FormEvent } from "react";
import { firstError } from "../api";
import type { useAnnotations } from "../hooks";
import { Panel } from "./Panel";

interface Props {
  name: string; // brand name
  slug: string;
  waves: string[];
  notes: ReturnType<typeof useAnnotations>;
}

/**
 * Notes pinned to months ("price rise announced"). Each one is numbered,
 * and the same number marks its month on the trend charts. A note can be
 * for this brand or for every brand page (a market event).
 */
export function NotesPanel({ name, slug, waves, notes }: Props) {
  const [wave, setWave] = useState(waves.at(-1) ?? "");
  const [text, setText] = useState("");
  const [everyBrand, setEveryBrand] = useState(false);
  const { add, remove } = notes;
  const input = useRef<HTMLInputElement>(null);

  const submit = (event: FormEvent) => {
    event.preventDefault();
    add.mutate(
      { wave, text, brand: everyBrand ? null : slug },
      { onSuccess: () => setText("") },
    );
  };

  return (
    <Panel
      className="lg:col-span-2"
      title="Notes"
      subtitle="Pin what happened to a month (a launch, a price change), and read the charts against it. Only you see your notes."
    >
      {notes.notes.length > 0 && (
        <ol className="mb-3 space-y-1.5 text-sm">
          {notes.notes.map((note, i) => (
            <li key={note.id} className="flex flex-wrap items-baseline gap-2">
              <span className="muted w-5 text-right tabular-nums">{i + 1}.</span>
              <span className="muted w-16 tabular-nums">{note.wave}</span>
              <span className="min-w-0 flex-1">
                {note.text}
                {note.brand === null && <span className="muted text-xs"> · every brand</span>}
              </span>
              <button
                type="button"
                onClick={() => remove.mutate(note.id, { onSuccess: () => input.current?.focus() })}
                className="link text-xs print:hidden"
                aria-label={`Delete note: ${note.text}`}
              >
                Delete
              </button>
            </li>
          ))}
        </ol>
      )}
      <form onSubmit={submit} className="flex flex-wrap items-center gap-2 print:hidden">
        <select className="select" aria-label="Month" value={wave} onChange={(e) => setWave(e.target.value)}>
          {[...waves].reverse().map((w) => <option key={w} value={w}>{w}</option>)}
        </select>
        <input
          ref={input}
          className="select min-w-0 flex-1"
          placeholder={`What happened at ${name}?`}
          aria-label="Note"
          maxLength={140}
          value={text}
          onChange={(e) => setText(e.target.value)}
        />
        <label className="muted flex items-center gap-1 text-xs">
          <input type="checkbox" checked={everyBrand} onChange={(e) => setEveryBrand(e.target.checked)} />
          Every brand
        </label>
        <button type="submit" className="chip chip-on" disabled={!text.trim() || add.isPending}>
          Add note
        </button>
      </form>
      {(add.error || remove.error) && (
        <p role="alert" className="mt-1 text-xs text-red-600 dark:text-red-400">{firstError(add.error ?? remove.error)}</p>
      )}
    </Panel>
  );
}
