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
  assignee_id: string | null;
  version: number;
};

export default function TicketDetails({
  id, token, viewer, onClose, onChanged,
}: {
  id: string;
  token: string;
  viewer: { id: string; role: string } | null;
  onClose: () => void;
  onChanged: () => void;
}) {
  const [ticket, setTicket] = useState<Details | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const pendingClaim = useRef<AbortController | null>(null);
  const [claiming, setClaiming] = useState(false);
  const [claimMessage, setClaimMessage] = useState("");

  useEffect(() => {
    heading.current?.focus();
    return () => pendingClaim.current?.abort();
  }, []);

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

  async function claimTicket() {
    if (!ticket || pendingClaim.current) return;
    const abort = new AbortController();
    pendingClaim.current = abort;
    setClaiming(true);
    setClaimMessage("");
    try {
      const response = await fetch(`/api/local/tickets/${encodeURIComponent(id)}/claim`, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ version: ticket.version }),
        signal: abort.signal,
      });
      if (abort.signal.aborted) return;
      if (response.ok) {
        const updated: Details = await response.json();
        if (abort.signal.aborted) return;
        setTicket(updated);
        setClaimMessage("Ticket assigned to you.");
        onChanged();
      } else if (response.status === 409 || response.status === 404) {
        setTicket(null);
        setClaimMessage("The ticket changed. Review its updated details before trying again.");
        setAttempt(value => value + 1);
        onChanged();
      } else {
        setClaimMessage(response.status === 401 ? "Your local sign-in expired. Switch accounts to sign in again." :
          response.status === 403 ? "You don’t have permission to claim this ticket." :
            "Couldn’t confirm the claim. Check the current ticket before trying again.");
        if (response.status >= 500) {
          setTicket(null);
          setAttempt(value => value + 1);
        }
      }
    } catch {
      if (!abort.signal.aborted) {
        setClaimMessage("Couldn’t confirm the claim. Check the current ticket before trying again.");
        setTicket(null);
        setAttempt(value => value + 1);
      }
    } finally {
      pendingClaim.current = null;
      if (!abort.signal.aborted) setClaiming(false);
    }
  }

  return (
    <section className="panel ticket-details" aria-labelledby="ticket-details-heading">
      <div className="heading">
        <h2 id="ticket-details-heading" ref={heading} tabIndex={-1}>{ticket?.title ?? "Ticket details"}</h2>
        <button type="button" onClick={onClose}>Back to tickets</button>
      </div>
      {claimMessage && <p role="status">{claimMessage}</p>}
      {error ? <div role="alert">
        <p>{error}</p>
        <button type="button" onClick={() => { setError(""); setAttempt(value => value + 1); }}>Retry</button>
      </div> : ticket ? <>
        <dl className="ticket-facts">
          <div><dt>Status</dt><dd><span className="status" data-status={ticket.status}>{statusLabels[ticket.status]}</span></dd></div>
          <div><dt>Priority</dt><dd>{ticket.priority ? priorityLabels[ticket.priority] : "Awaiting triage"}</dd></div>
          <div><dt>Assignment</dt><dd>{ticket.assignee_id === null ? "Unassigned" :
            ticket.assignee_id === viewer?.id ? "Assigned to you" : "Assigned"}</dd></div>
          <div><dt>Impact</dt><dd>{impactLabels[ticket.impact]}</dd></div>
          <div><dt>Ticket ID</dt><dd>{ticket.id}</dd></div>
          <div><dt>Created</dt><dd>{new Date(ticket.created_at).toLocaleString()}</dd></div>
          <div><dt>Updated</dt><dd>{new Date(ticket.updated_at).toLocaleString()}</dd></div>
        </dl>
        {viewer?.role === "agent" && ticket.status === "open" && ticket.assignee_id === null &&
          <button type="button" className="primary" disabled={claiming} onClick={claimTicket}>
            {claiming ? "Claiming…" : "Claim ticket"}
          </button>}
        <h3>Description</h3>
        <p className="ticket-description">{ticket.description}</p>
      </> : <p role="status">Loading ticket…</p>}
    </section>
  );
}
