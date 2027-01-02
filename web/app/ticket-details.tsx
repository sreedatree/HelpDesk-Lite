"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import TicketAttachments from "./ticket-attachments";
import TicketAudit from "./ticket-audit";
import { TimelineEntry } from "./activity-timeline";
import TicketComments from "./ticket-comments";
import NewTicketForm, { type SavedTicket } from "./new-ticket-form";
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
  requester_id: string;
  assignee_id: string | null;
  version: number;
  resolution: string | null;
  due_at: string | null;
  is_overdue: boolean;
  reopen_deadline: string | null;
  follow_up_of_id: string | null;
  public_history?: {
    id: string;
    kind: "resolved" | "reopened";
    actor_name: string;
    occurred_at: string;
    public_summary: string | null;
  }[];
  resolution_history: { cycle_no: number; closed_at: string; public_summary: string }[];
};

type AssignmentAgent = { id: string; name: string };
type TicketAction = "assign" | "claim" | "start" | "resolve" | "reopen" | "priority" | "archive";
type Priority = keyof typeof priorityLabels;

const actionMessages: Record<TicketAction, string> = {
  archive: "Ticket archived.",
  assign: "Ticket assignment saved.",
  claim: "Ticket assigned to you.",
  start: "Ticket moved to In progress.",
  resolve: "Ticket resolved and closed.",
  reopen: "Ticket reopened.",
  priority: "Priority updated.",
};

export default function TicketDetails({
  id, token, viewer, attachmentsEnabled, onClose, onChanged, onOpenRelated, onFollowupSaved, onArchived,
}: {
  id: string;
  token: string;
  viewer: { id: string; role: string } | null;
  attachmentsEnabled: boolean;
  onClose: () => void;
  onChanged: () => void;
  onArchived: () => void;
  onOpenRelated: (id: string) => void;
  onFollowupSaved: (ticket: SavedTicket) => void;
}) {
  const [ticket, setTicket] = useState<Details | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const heading = useRef<HTMLHeadingElement>(null);
  const pendingAction = useRef<AbortController | null>(null);
  const [action, setAction] = useState<TicketAction | null>(null);
  const [actionMessage, setActionMessage] = useState("");
  const [resolution, setResolution] = useState("");
  const [agents, setAgents] = useState<AssignmentAgent[] | null>(null);
  const [agentError, setAgentError] = useState("");
  const [agentRefresh, setAgentRefresh] = useState(0);
  const [selectedAssignee, setSelectedAssignee] = useState("");
  const [priority, setPriority] = useState<Priority | "">("");
  const [showFollowup, setShowFollowup] = useState(false);
  const followupButton = useRef<HTMLButtonElement>(null);
  const [expiredDeadline, setExpiredDeadline] = useState<string | null>(null);
  const deadline = ticket?.reopen_deadline ?? null;
  const ownsClosedTicket = viewer?.role === "requester" &&
    ticket?.requester_id === viewer.id && ticket.status === "closed";
  const canReopen = ownsClosedTicket && deadline !== null && deadline !== expiredDeadline;
  const history = ticket?.resolution_history ?? [];
  const publicHistory = ticket?.public_history ?? [];

  useEffect(() => {
    if (!ownsClosedTicket || !deadline) return;
    const remaining = new Date(deadline).getTime() - Date.now();
    const timeout = window.setTimeout(() => setExpiredDeadline(deadline), Math.max(0, remaining));
    return () => window.clearTimeout(timeout);
  }, [ownsClosedTicket, deadline]);

  useEffect(() => {
    heading.current?.focus();
    return () => pendingAction.current?.abort();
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

  useEffect(() => {
    if (viewer?.role !== "admin") return;
    const controller = new AbortController();
    async function loadAgents() {
      setAgents(null);
      setAgentError("");
      try {
        const response = await fetch("/api/local/tickets/assignment-agents", {
          headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: controller.signal,
        });
        if (!response.ok) {
          const payload = await response.json().catch(() => null);
          throw new Error(typeof payload?.detail === "string" ? payload.detail : "Couldn’t load agents.");
        }
        const data: AssignmentAgent[] = await response.json();
        if (!controller.signal.aborted) setAgents(data);
      } catch (error) {
        if (!controller.signal.aborted) setAgentError(error instanceof Error ? error.message : "Couldn’t load agents.");
      }
    }
    void loadAgents();
    return () => controller.abort();
  }, [viewer?.role, token, agentRefresh]);

  async function updateTicket(nextAction: TicketAction) {
    if (!ticket || pendingAction.current) return;
    if (nextAction === "assign" && (!selectedAssignee || selectedAssignee === ticket.assignee_id || viewer?.role !== "admin")) return;
    if (nextAction === "archive" && (viewer?.role !== "admin" || ticket.status !== "closed" ||
        !window.confirm("Archive this closed ticket? It will disappear from normal results until an admin restores it."))) return;
    const abort = new AbortController();
    pendingAction.current = abort;
    setAction(nextAction);
    setActionMessage("");
    try {
      const ticketUrl = `/api/local/tickets/${encodeURIComponent(id)}`;
      const body = { version: ticket.version,
        ...(nextAction === "resolve" ? { resolution: resolution.trim() } : {}),
        ...(nextAction === "priority" ? { priority } : {}),
        ...(nextAction === "assign" ? { assignee_id: selectedAssignee } : {}),
      };
      const response = await fetch(nextAction === "priority" ? ticketUrl : `${ticketUrl}/${nextAction}`, {
        method: nextAction === "priority" ? "PATCH" : "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: abort.signal,
      });
      if (abort.signal.aborted) return;
      if (response.ok) {
        if (nextAction === "archive") { onArchived(); return; }
        const updated: Details = await response.json();
        if (abort.signal.aborted) return;
        setTicket(updated);
        if (nextAction === "resolve") setResolution("");
        if (nextAction === "priority") setPriority("");
        if (nextAction === "assign") setSelectedAssignee("");
        setActionMessage(actionMessages[nextAction]);
        onChanged();
      } else if (response.status === 409 || response.status === 404) {
        if (nextAction === "assign") { setSelectedAssignee(""); setAgentRefresh(value => value + 1); }
        setTicket(null);
        const payload = await response.json().catch(() => null);
        if (abort.signal.aborted) return;
        setActionMessage(nextAction === "reopen" && response.status === 409 && typeof payload?.detail === "string"
          ? payload.detail
          : "The ticket changed. Review its updated details before trying again.");
        setAttempt(value => value + 1);
        onChanged();
      } else if (nextAction === "assign" && response.status === 422) {
        const payload = await response.json().catch(() => null);
        if (!abort.signal.aborted) {
          setActionMessage(typeof payload?.detail === "string" ? payload.detail : "Choose an active support agent.");
          setSelectedAssignee("");
          setAgentRefresh(value => value + 1);
        }
      } else {
        setActionMessage(response.status === 401 ? "Your local sign-in expired. Switch accounts to sign in again." :
          response.status === 403 ? "You don’t have permission to change this ticket." :
            "Couldn’t confirm the change. Check the current ticket before trying again.");
        if (response.status >= 500) {
          setTicket(null);
          setAttempt(value => value + 1);
        }
        if (nextAction === "archive" && response.status === 503) {
          const payload = await response.json().catch(() => null);
          if (!abort.signal.aborted && typeof payload?.detail === "string") setActionMessage(payload.detail);
        }
      }
    } catch {
      if (!abort.signal.aborted) {
        setActionMessage("Couldn’t confirm the change. Check the current ticket before trying again.");
        setTicket(null);
        setAttempt(value => value + 1);
      }
    } finally {
      pendingAction.current = null;
      if (!abort.signal.aborted) setAction(null);
    }
  }

  function submitResolution(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!resolution.trim()) {
      setActionMessage("Enter a public resolution before closing the ticket.");
      return;
    }
    void updateTicket("resolve");
  }

  return (
    <section className="panel ticket-details" aria-labelledby="ticket-details-heading">
      <div className="heading">
        <h1 id="ticket-details-heading" ref={heading} tabIndex={-1}>{ticket?.title ?? "Ticket details"}</h1>
        <button type="button" onClick={onClose}><span aria-hidden="true">← </span>Back to tickets</button>
      </div>
      {actionMessage && <p role="status">{actionMessage}</p>}
      {error ? <div role="alert">
        <p>{error}</p>
        <button type="button" onClick={() => { setError(""); setAttempt(value => value + 1); }}>Retry</button>
      </div> : ticket ? <>
        <dl className="ticket-facts">
          <div><dt>Status</dt><dd className="status-group">
            <span className="status" data-status={ticket.status}>{statusLabels[ticket.status]}</span>
            {ticket.is_overdue && <span className="status overdue">Overdue</span>}
          </dd></div>
          <div><dt>Priority</dt><dd>{ticket.priority ? priorityLabels[ticket.priority] : "Awaiting triage"}</dd></div>
          {ticket.due_at && <div><dt>Resolution target</dt><dd>
            <time dateTime={ticket.due_at}>{new Date(ticket.due_at).toLocaleString()}</time>
          </dd></div>}
          <div><dt>Assignment</dt><dd>{ticket.assignee_id === null ? "Unassigned" :
            ticket.assignee_id === viewer?.id ? "Assigned to you" :
              viewer?.role === "admin" ? agents?.find(agent => agent.id === ticket.assignee_id)?.name ?? "Assigned" : "Assigned"}</dd></div>
          <div><dt>Impact</dt><dd>{impactLabels[ticket.impact]}</dd></div>
          <div><dt>Ticket ID</dt><dd>{ticket.id}</dd></div>
          {ticket.follow_up_of_id && <div><dt>Original ticket</dt><dd>
            <button className="ticket-link" type="button" onClick={() => { if (ticket.follow_up_of_id) onOpenRelated(ticket.follow_up_of_id); }}>
              View original ticket
            </button>
          </dd></div>}
          <div><dt>Created</dt><dd>{new Date(ticket.created_at).toLocaleString()}</dd></div>
          <div><dt>Updated</dt><dd>{new Date(ticket.updated_at).toLocaleString()}</dd></div>
        </dl>
        {viewer?.role === "admin" && ticket.status !== "closed" &&
          <section className="ticket-comments" aria-labelledby="assignment-heading">
            <div className="heading">
              <h3 id="assignment-heading">Assign support agent</h3>
              <button type="button" disabled={action !== null || (!agents && !agentError)}
                onClick={() => { setSelectedAssignee(""); setAgentRefresh(value => value + 1); }}>Refresh agents</button>
            </div>
            {agentError ? <p role="alert">{agentError}</p> : agents === null ? <p role="status">Loading agents…</p> :
              agents.length === 0 ? <p>No active support agents are available.</p> :
                <form className="form-row" onSubmit={event => { event.preventDefault(); void updateTicket("assign"); }}>
                  <label htmlFor="ticket-assignee">Support agent</label>
                  <select id="ticket-assignee" value={selectedAssignee} disabled={action !== null}
                    onChange={event => setSelectedAssignee(event.target.value)}>
                    <option value="">Choose an agent</option>
                    {agents.map(agent => <option key={agent.id} value={agent.id}
                      disabled={agent.id === ticket.assignee_id}>{agent.name}{agent.id === ticket.assignee_id ? " (current)" : ""}</option>)}
                  </select>
                  <button className="primary" type="submit" disabled={action !== null || !selectedAssignee ||
                    selectedAssignee === ticket.assignee_id || !agents.some(agent => agent.id === selectedAssignee)}>
                    {action === "assign" ? "Saving…" : ticket.assignee_id ? "Reassign ticket" : "Assign ticket"}
                  </button>
                </form>}
            <p>Assignment keeps the ticket’s routing team, status and resolution target unchanged.</p>
          </section>}
        {(viewer?.role === "agent" || viewer?.role === "admin") && ticket.status !== "closed" &&
          <form className="form-row" onSubmit={event => {
            event.preventDefault();
            if (priority && priority !== ticket.priority) void updateTicket("priority");
          }}>
            <label>Set priority <select value={priority || ticket.priority || ""} disabled={action !== null}
              onChange={event => setPriority(event.target.value as Priority | "")}>
              <option value="" disabled>Choose a priority</option>
              {Object.entries(priorityLabels).map(([key, value]) => <option key={key} value={key}>{value}</option>)}
            </select></label>
            <button type="submit" disabled={!priority || priority === ticket.priority || action !== null}>
              {action === "priority" ? "Saving…" : "Save priority"}
            </button>
          </form>}
        {viewer?.role === "agent" && ticket.status === "open" && ticket.assignee_id === null &&
          <button type="button" className="primary" disabled={action !== null} onClick={() => updateTicket("claim")}>
            {action === "claim" ? "Claiming…" : "Claim ticket"}
          </button>}
        {viewer?.role === "agent" && ticket.status === "open" && ticket.assignee_id === viewer.id &&
          <button type="button" className="primary" disabled={action !== null} onClick={() => updateTicket("start")}>
            {action === "start" ? "Starting…" : "Start work"}
          </button>}
        {ownsClosedTicket && deadline && <div>
          {canReopen ? <>
            <p>Reopen before <time dateTime={deadline}>{new Date(deadline).toLocaleString()}</time>.</p>
            <button type="button" className="primary" disabled={action !== null} onClick={() => {
              if (Date.now() >= new Date(deadline).getTime()) {
                setExpiredDeadline(deadline);
                return;
              }
              void updateTicket("reopen");
            }}>{action === "reopen" ? "Reopening…" : "Reopen ticket"}</button>
          </> : <>
            <p>The seven-day reopening window has ended.</p>
            <button ref={followupButton} type="button" className="primary" aria-expanded={showFollowup}
              onClick={() => setShowFollowup(true)}>Create linked follow-up</button>
            {showFollowup && <NewTicketForm token={token} original={{ id: ticket.id, title: ticket.title }}
              onCancel={() => { setShowFollowup(false); followupButton.current?.focus(); }}
              onSaved={onFollowupSaved} />}
          </>}
        </div>}
        <h3>Description</h3>
        <p className="ticket-description">{ticket.description}</p>
        {attachmentsEnabled ? <TicketAttachments key={`attachments-${ticket.id}-${viewer?.id}`} id={ticket.id} token={token}
          canUpload={Boolean(viewer && ticket.status !== "closed")} busy={action !== null} />
          : <p>File attachments are unavailable in staging.</p>}
        <TicketComments key={ticket.id} id={ticket.id} token={token}
          canReply={Boolean(viewer && ticket.status !== "closed")} busy={action !== null} />
        {(viewer?.role === "agent" || viewer?.role === "admin") &&
          <TicketComments key={`internal-${ticket.id}`} id={ticket.id} token={token} internal
            canReply={ticket.status !== "closed"} busy={action !== null} />}
        {publicHistory.length > 0 ? <section className="ticket-activity" aria-labelledby="resolution-history-heading">
          <h3 id="resolution-history-heading">Resolution history</h3>
          <p className="timeline-caption">Public updates · Newest first</p>
          <ol className="activity-timeline" role="list">
            {publicHistory.map(entry => <TimelineEntry key={entry.id}
              title={`${entry.kind === "resolved" ? "Resolved" : "Reopened"} by ${entry.actor_name}`} occurredAt={entry.occurred_at}>
              {entry.public_summary && <p className="ticket-description timeline-summary">{entry.public_summary}</p>}
            </TimelineEntry>)}
          </ol>
        </section> : history.length > 0 ? <section className="ticket-activity" aria-labelledby="resolution-history-heading">
          <h3 id="resolution-history-heading">Resolution history</h3>
          <p className="timeline-caption">Public updates · Newest first</p>
          <ol className="activity-timeline" role="list">
            {history.map(entry => <TimelineEntry key={entry.cycle_no} title={`Cycle ${entry.cycle_no}`} occurredAt={entry.closed_at}>
              <p className="ticket-description timeline-summary">{entry.public_summary}</p>
            </TimelineEntry>)}
          </ol>
        </section> : ticket.resolution && <section aria-label="Public resolution">
          <h3>Public resolution</h3>
          <p className="ticket-description">{ticket.resolution}</p>
        </section>}
        {viewer?.role === "admin" && ticket.status === "closed" && <section className="ticket-comments">
          <h3>Archive ticket</h3>
          <p>Hide this closed ticket from normal results without deleting its records.</p>
          <button type="button" disabled={action !== null} onClick={() => void updateTicket("archive")}>
            {action === "archive" ? "Archiving…" : "Archive ticket"}
          </button>
        </section>}
        {viewer?.role === "admin" && <TicketAudit key={`${ticket.id}-${ticket.version}`} id={ticket.id} token={token} />}
        {viewer?.role === "agent" && ticket.status === "in_progress" && ticket.assignee_id === viewer.id &&
          <form className="resolve-form" onSubmit={submitResolution}>
            <label htmlFor="public-resolution">Public resolution</label>
            <p id="resolution-help">The requester will be able to read this.</p>
            <textarea id="public-resolution" aria-describedby="resolution-help" required
              rows={4} maxLength={5000} value={resolution} disabled={action !== null}
              onChange={event => setResolution(event.target.value)} />
            <button type="submit" className="primary" disabled={action !== null}>
              {action === "resolve" ? "Closing…" : "Resolve and close"}
            </button>
          </form>}
      </> : <p role="status">Loading ticket…</p>}
    </section>
  );
}
