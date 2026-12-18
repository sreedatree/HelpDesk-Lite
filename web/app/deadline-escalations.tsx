"use client";

import { useEffect, useState } from "react";

type Escalation = { ticket_id: string; title: string; cycle_no: number; due_at: string; escalated_at: string };

export default function DeadlineEscalations({
  token, onOpenTicket, refresh,
}: {
  token: string;
  onOpenTicket: (id: string, trigger: HTMLButtonElement) => void;
  refresh: number;
}) {
  const [escalations, setEscalations] = useState<Escalation[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    const abort = new AbortController();
    let loading = false;

    async function load() {
      if (loading) return;
      loading = true;
      try {
        const response = await fetch("/api/local/deadline-escalations", {
          headers: { Authorization: `Bearer ${token}` },
          signal: abort.signal,
        });
        if (!response.ok) {
          const payload = await response.json().catch(() => null);
          throw new Error(typeof payload?.detail === "string" && response.status === 503
            ? payload.detail : `Couldn’t load escalations (HTTP ${response.status}).`);
        }
        const rows: Escalation[] = await response.json();
        if (!abort.signal.aborted) {
          setEscalations(rows);
          setError("");
        }
      } catch (failure) {
        if (!abort.signal.aborted) setError(failure instanceof Error ? failure.message : "Couldn’t load escalations.");
      } finally {
        loading = false;
      }
    }

    void load();
    const timer = window.setInterval(() => { void load(); }, 30_000);
    return () => {
      window.clearInterval(timer);
      abort.abort();
    };
  }, [token, refresh]);

  return (
    <section className="panel reminder-panel" aria-labelledby="deadline-escalations-heading">
      <h2 id="deadline-escalations-heading">Overdue escalations</h2>
      {error ? <p role="alert">{error}</p> : escalations === null ?
        <p role="status">Loading escalations…</p> : escalations.length === 0 ?
          <p>No active escalations.</p> : (
            <ul>
              {escalations.map(item => <li key={`${item.ticket_id}:${item.cycle_no}`}>
                <button type="button" className="ticket-link"
                  onClick={event => onOpenTicket(item.ticket_id, event.currentTarget)}>{item.title}</button>
                {" · Due "}<time dateTime={item.due_at}>{new Date(item.due_at).toLocaleString()}</time>
                {" · Escalated "}<time dateTime={item.escalated_at}>{new Date(item.escalated_at).toLocaleString()}</time>
              </li>)}
            </ul>
          )}
    </section>
  );
}
