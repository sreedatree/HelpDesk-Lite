"use client";

import { useEffect, useRef, useState } from "react";
import { impactLabels, priorityLabels, statusLabels } from "./ticket-labels";

type Details = {
  id: string;
  title: string;
  description: string;
  status: keyof typeof statusLabels;
  priority: keyof typeof priorityLabels | null;
  impact: keyof typeof impactLabels;
  created_at: string;
  updated_at: string;
};

export default function TicketDetails({
  id, token, onClose,
}: {
  id: string;
  token: string;
  onClose: () => void;
}) {
  const [ticket, setTicket] = useState<Details | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);

  useEffect(() => { heading.current?.focus(); }, []);

  useEffect(() => {
    const abort = new AbortController();
    async function load() {
      try {
        const response = await fetch(`/api/local/tickets/${encodeURIComponent(id)}`, {
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
          signal: abort.signal,
        });
        if (!response.ok) {
          if (abort.signal.aborted) return;
          setError(response.status === 404 ? "This ticket is unavailable." :
            response.status === 401 ? "Your local sign-in expired. Switch accounts to sign in again." :
              "Couldn’t load this ticket. Try again.");
          return;
        }
        const details: Details = await response.json();
        if (!abort.signal.aborted) setTicket(details);
      } catch {
        if (!abort.signal.aborted) setError("Couldn’t load this ticket. Try again.");
      }
    }
    void load();
    return () => abort.abort();
  }, [id, token, attempt]);

  return (
    <section className="panel ticket-details" aria-labelledby="ticket-details-heading">
      <div className="heading">
        <h2 id="ticket-details-heading" ref={heading} tabIndex={-1}>{ticket?.title ?? "Ticket details"}</h2>
        <button type="button" onClick={onClose}>Back to tickets</button>
      </div>
      {error ? <div role="alert">
        <p>{error}</p>
        <button type="button" onClick={() => { setError(""); setAttempt(value => value + 1); }}>Retry</button>
      </div> : ticket ? <>
        <dl className="ticket-facts">
          <div><dt>Status</dt><dd><span className="status" data-status={ticket.status}>{statusLabels[ticket.status]}</span></dd></div>
          <div><dt>Priority</dt><dd>{ticket.priority ? priorityLabels[ticket.priority] : "Awaiting triage"}</dd></div>
          <div><dt>Impact</dt><dd>{impactLabels[ticket.impact]}</dd></div>
          <div><dt>Ticket ID</dt><dd>{ticket.id}</dd></div>
          <div><dt>Created</dt><dd>{new Date(ticket.created_at).toLocaleString()}</dd></div>
          <div><dt>Updated</dt><dd>{new Date(ticket.updated_at).toLocaleString()}</dd></div>
        </dl>
        <h3>Description</h3>
        <p className="ticket-description">{ticket.description}</p>
      </> : <p role="status">Loading ticket…</p>}
    </section>
  );
}
