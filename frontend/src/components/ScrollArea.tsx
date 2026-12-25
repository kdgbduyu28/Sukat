import type { ReactNode } from "react";

/**
 * A box that scrolls by itself: named and focusable, so the arrow keys can
 * scroll it too. `relative` keeps screen-reader-only text inside it; that text
 * is absolutely positioned and would otherwise widen the whole page.
 */
export function ScrollArea({ label, className, children }: { label: string; className: string; children: ReactNode }) {
  return (
    <div role="region" aria-label={label} tabIndex={0} className={`relative ${className}`}>
      {children}
    </div>
  );
}
