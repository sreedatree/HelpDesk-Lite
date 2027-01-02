"use client";

import { useEffect, useState } from "react";
import { priorityLabels, statusLabels } from "./ticket-labels";
import { TimelineEntry } from "./activity-timeline";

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
function displayValue(field: string, value: unknown): string {
  if (value === null) return field === "assignee_name" ? "Unassigned" : field === "priority" ? "Awaiting triage" : "Not set";
  if (typeof value !== "string") return JSON.stringify(value) ?? "Not set";
  if (field === "status") return Object.hasOwn(statusLabels, value) ? statusLabels[value as keyof typeof statusLabels] : value;
  if (field === "priority") return Object.hasOwn(priorityLabels, value) ? priorityLabels[value as keyof typeof priorityLabels] : value;
  return value;
}

function AuditSummary({ event }: { event: AuditEvent }) {
  // Prefer names and familiar status/priority labels. Identifiers and unrecognized
  // audit fields remain available verbatim in the administrator-only disclosure.
  const fields = [["assignee_name", "Assignee"], ["priority", "Priority"], ["status", "Status"]] as const;
  const changes = fields.flatMap(([field, label]) => {
    const change = event.changed_fields[field];
    if (typeof change !== "object" || change === null || !("from" in change) || !("to" in change)) return [];
    return [{ field, label, from: displayValue(field, change.from), to: displayValue(field, change.to) }];
  });
  if (changes.length) return <dl className="timeline-changes">
    {changes.map(change => <div key={change.field}>
      <dt>{change.label}</dt><dd><span>{change.from}</span><span aria-label="changed to" role="img">→</span><strong>{change.to}</strong></dd>
    </div>)}
  </dl>;
  const explanation = event.action === "ticket_claimed" ? "The agent took ownership of this ticket." :
    event.action === "ticket_archived" ? "Removed from the active ticket queue." :
      event.action === "ticket_restored" ? "Returned to the active ticket queue." : null;
  return explanation ? <p className="timeline-summary">{explanation}</p> : null;
}

export default function TicketAudit({ id, token }: { id: string; token: string }) {
  const [page, setPage] = useState(1);
  const [attempt, setAttempt] = useState(0);
  const [result, setResult] = useState<{
    page: number;
    attempt: number;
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
          if (!controller.signal.aborted) setResult({ page, attempt, data });
          return;
        }
        const error = await response.json();
        throw new Error(typeof error.detail === "string" ? error.detail : "Couldn’t load audit history.");
      } catch (error) {
        if (!controller.signal.aborted) {
          setResult({ page, attempt, message: error instanceof Error ? error.message : "Couldn’t load audit history." });
        }
      }
    }

    void load();
    return () => controller.abort();
  }, [id, token, page, attempt]);

  const current = result?.page === page && result.attempt === attempt ? result : null;
  return (
    <section className="ticket-activity" aria-labelledby="ticket-audit-heading">
      <h3 id="ticket-audit-heading">Audit history</h3>
      <p className="timeline-caption">Administrator only · Newest first</p>
      {!current && <p role="status">Loading audit history…</p>}
      {current?.message && <div className="timeline-error"><p role="alert">{current.message}</p>
        <button type="button" onClick={() => setAttempt(value => value + 1)}>Retry audit history</button>
      </div>}
      {current?.data?.items.length === 0 && <p className="timeline-empty">No audit events on this page.</p>}
      {current?.data && current.data.items.length > 0 && (
        <ol className="activity-timeline" role="list">
          {current.data.items.map(event => (
            <TimelineEntry key={event.id} title={`${Object.hasOwn(actionLabels, event.action) ? actionLabels[event.action] : event.action.replaceAll("_", " ")} by ${event.actor_name}`} occurredAt={event.occurred_at}>
              <AuditSummary event={event} />
              <details className="timeline-technical">
                <summary>Technical details</summary>
                <pre>{JSON.stringify(event.changed_fields, null, 2)}</pre>
              </details>
            </TimelineEntry>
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
