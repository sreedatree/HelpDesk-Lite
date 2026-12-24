"use client";

import { useEffect, useState } from "react";
import { priorityLabels, statusLabels } from "./ticket-labels";

type AuditEvent = {
  id: string;
  action: string;
  actor_name: string;
  occurred_at: string;
  changed_fields: Record<string, unknown>;
};

type AuditPage = { items: AuditEvent[]; has_next: boolean };

const actionLabels: Record<string, string> = {
  ticket_archived: "Archived",
  ticket_restored: "Restored",
  ticket_claimed: "Claimed",
  ticket_assigned: "Assigned",
  ticket_reassigned: "Reassigned",
  ticket_started: "Started work",
  ticket_closed: "Resolved and closed",
  ticket_reopened: "Reopened",
  ticket_priority_changed: "Changed priority",
};
const fieldLabels: Record<string, string> = {
  deleted_at: "Archive timestamp",
  assignee_id: "Assignee ID",
  assignee_name: "Assignee",
  priority: "Priority",
  status: "Status",
};

function displayValue(field: string, value: unknown): string {
  if (value === null) return (field === "assignee_id" || field === "assignee_name") ? "Unassigned" : "Not set";
  if (typeof value !== "string") return JSON.stringify(value) ?? "Not set";
  if (field === "status") return statusLabels[value as keyof typeof statusLabels] ?? value;
  if (field === "priority") return priorityLabels[value as keyof typeof priorityLabels] ?? value;
  return value;
}

export default function TicketAudit({ id, token }: { id: string; token: string }) {
  const [page, setPage] = useState(1);
  const [result, setResult] = useState<{
    page: number;
    data?: AuditPage;
    message?: string;
  } | null>(null);

  useEffect(() => {
    const controller = new AbortController();

    async function load() {
      try {
        const response = await fetch(`/api/local/tickets/${id}/audit?page=${page}`, {
          headers: { Authorization: `Bearer ${token}` },
          signal: controller.signal,
        });
        if (response.ok) {
          const data: AuditPage = await response.json();
          if (!controller.signal.aborted) setResult({ page, data });
          return;
        }
        const error = await response.json();
        throw new Error(typeof error.detail === "string" ? error.detail : "Couldn’t load audit history.");
      } catch (error) {
        if (!controller.signal.aborted) {
          setResult({ page, message: error instanceof Error ? error.message : "Couldn’t load audit history." });
        }
      }
    }

    void load();
    return () => controller.abort();
  }, [id, token, page]);

  const current = result?.page === page ? result : null;
  return (
    <section aria-labelledby="ticket-audit-heading">
      <h3 id="ticket-audit-heading">Audit history</h3>
      {!current && <p role="status">Loading audit history…</p>}
      {current?.message && <p role="alert">{current.message}</p>}
      {current?.data?.items.length === 0 && <p>No audit events on this page.</p>}
      {current?.data && current.data.items.length > 0 && (
        <ol className="resolution-history">
          {current.data.items.map(event => (
            <li key={event.id}>
              <strong>{actionLabels[event.action] ?? event.action.replaceAll("_", " ")} by {event.actor_name}</strong>{" · "}
              <time dateTime={event.occurred_at}>{new Date(event.occurred_at).toLocaleString()}</time>
              {Object.entries(event.changed_fields).map(([field, change]) => (
                <p key={field}>
                  <strong>{fieldLabels[field] ?? field.replaceAll("_", " ")}</strong>{" "}
                  {typeof change === "object" && change !== null && "from" in change && "to" in change
                    ? <>{displayValue(field, change.from)} → {displayValue(field, change.to)}</>
                    : displayValue(field, change)}
                </p>
              ))}
            </li>
          ))}
        </ol>
      )}
      {(page > 1 || current?.data?.has_next) && (
        <nav className="paging" aria-label="Audit history pages">
          <span role="status">Page {page}</span>
          <div>
            <button type="button" disabled={page === 1} onClick={() => setPage(page - 1)}>Previous</button>
            <button type="button" disabled={!current?.data?.has_next} onClick={() => setPage(page + 1)}>Next</button>
          </div>
        </nav>
      )}
    </section>
  );
}
