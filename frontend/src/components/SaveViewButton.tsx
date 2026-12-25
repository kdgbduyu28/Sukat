import { useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { firstError } from "../api";
import { useSavedViews } from "../hooks";
import { linkProps, useLocation } from "../router";

/** "☆ Save view": keeps the current page and everything in its address under a name. */
export function SaveViewButton() {
  const { path, params } = useLocation();
  const { save } = useSavedViews();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [saved, setSaved] = useState(false);
  const button = useRef<HTMLButtonElement>(null);

  /** The form is about to go, so focus returns to the button that opened it. */
  function close() {
    setOpen(false);
    button.current?.focus();
  }

  function closeOnEscape(event: KeyboardEvent) {
    if (event.key === "Escape" && open) close();
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    save.mutate(
      { name, path, query: params.toString() },
      {
        onSuccess: () => {
          close();
          setName("");
          setSaved(true);
          setTimeout(() => setSaved(false), 2500);
        },
      },
    );
  }

  return (
    <div className="relative print:hidden" onKeyDown={closeOnEscape}>
      <span role="status" className="sr-only">{saved ? "View saved" : ""}</span>
      <button
        ref={button}
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="rounded-lg px-3 py-1.5 text-sm text-slate-600 hover:bg-slate-200/60 dark:text-zinc-300 dark:hover:bg-zinc-800"
        aria-expanded={open}
      >
        {saved ? "✓ Saved" : "☆ Save view"}
      </button>
      {open && (
        <form onSubmit={submit} className="card absolute right-0 top-10 z-20 w-72 space-y-2 shadow-lg">
          <label className="block text-sm font-medium">
            Name this view
            <input
              autoFocus
              value={name}
              onChange={(e) => setName(e.target.value)}
              maxLength={80}
              placeholder="e.g. EV drivers in London"
              className="select mt-1 w-full px-3 py-2"
            />
          </label>
          {save.error && <p role="alert" className="text-xs text-red-600 dark:text-red-400">{firstError(save.error)}</p>}
          <div className="flex items-center gap-2">
            <button
              type="submit"
              disabled={!name.trim() || save.isPending}
              className="rounded-lg bg-indigo-600 px-3 py-1.5 text-sm font-medium text-white disabled:opacity-50"
            >
              {save.isPending ? "Saving…" : "Save"}
            </button>
            <a {...linkProps("/saved")} onClickCapture={() => setOpen(false)} className="link ml-auto text-xs">
              All saved views
            </a>
          </div>
        </form>
      )}
    </div>
  );
}
