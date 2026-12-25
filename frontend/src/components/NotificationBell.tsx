import { useRef, useState, type KeyboardEvent } from "react";
import { useNotifications } from "../hooks";
import { linkProps } from "../router";
import { SignificantBadge } from "./LowBaseBadge";

/** A bell with the unread count; opening it lists alerts and marks them read. */
export function NotificationBell() {
  const { list, markRead } = useNotifications();
  const [open, setOpen] = useState(false);
  const button = useRef<HTMLButtonElement>(null);
  const unread = list.data?.unread ?? 0;
  const items = list.data?.items ?? [];

  function toggle() {
    const next = !open;
    setOpen(next);
    if (next && unread > 0) markRead.mutate();
  }

  function closeOnEscape(event: KeyboardEvent) {
    if (event.key !== "Escape" || !open) return;
    setOpen(false);
    button.current?.focus();
  }

  return (
    <div className="print:hidden sm:relative" onKeyDown={closeOnEscape}>
      <button
        ref={button}
        type="button"
        onClick={toggle}
        aria-expanded={open}
        aria-label={unread ? `Alerts, ${unread} unread` : "Alerts"}
        className="relative rounded p-1.5 text-slate-600 hover:bg-slate-200/60 dark:text-zinc-300 dark:hover:bg-zinc-800"
      >
        <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
          <path d="M6 8a6 6 0 1 1 12 0c0 7 3 9 3 9H3s3-2 3-9M10.3 21a1.94 1.94 0 0 0 3.4 0" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 min-w-[1.1rem] rounded-full bg-orange-700 px-1 text-[10px] font-semibold leading-[1.1rem] text-white">
            {unread}
          </span>
        )}
      </button>
      {open && (
        // On phones the bell can wrap to the left edge, so the list hangs from the whole header.
        <div className="card absolute inset-x-0 top-full z-20 mt-1 p-0 shadow-lg sm:inset-x-auto sm:right-0 sm:top-10 sm:mt-0 sm:w-80">
          <p className="border-b border-slate-100 px-4 py-2 text-sm font-semibold dark:border-zinc-800">Alerts</p>
          {items.length === 0 ? (
            <p className="muted px-4 py-3 text-sm">
              Nothing yet. Watch a brand from its page, and you'll hear here when it moves significantly.
            </p>
          ) : (
            <ul className="relative max-h-80 overflow-auto">
              {items.map((alert) => (
                <li key={alert.id}>
                  <a
                    {...linkProps(`/brands/${alert.brand}`)}
                    onClickCapture={() => setOpen(false)}
                    className={`flex flex-wrap items-center gap-2 px-4 py-2 text-sm hover:bg-slate-50 dark:hover:bg-zinc-800 ${alert.read ? "" : "font-medium"}`}
                  >
                    <span>{alert.brand_name}</span>
                    <span className="muted text-xs">{alert.kind === "nps" ? "NPS" : "consideration"}</span>
                    <SignificantBadge value={alert.change} unit={alert.kind === "nps" ? "" : " pts"} />
                    <span className="muted ml-auto text-xs">{alert.wave}</span>
                  </a>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
