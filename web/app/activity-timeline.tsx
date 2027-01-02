import type { ReactNode } from "react";

/** Shared presentation only: callers supply the history their role may read. */
export function TimelineEntry({ title, occurredAt, children }: {
  title: string; occurredAt: string; children?: ReactNode;
}) {
  return <li className="timeline-entry">
    <div className="timeline-card">
      <div className="timeline-entry-heading">
        <strong>{title}</strong>
        <time dateTime={occurredAt}>{new Date(occurredAt).toLocaleString()}</time>
      </div>
      {children}
    </div>
  </li>;
}
