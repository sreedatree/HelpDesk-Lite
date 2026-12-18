"use client";

import { useEffect, useState } from "react";

type Reminder = { ticket_id: string; title: string; cycle_no: number; due_at: string };

async function reminderError(response: Response): Promise<Error> {
  if (response.status === 401) return new Error("Sign in again with Jo’s token from the running API.");
  if (response.status === 403) return new Error("Deadline reminders are available to support agents.");
  if (response.status === 404) return new Error("The running API doesn’t have the reminder route.");
  const payload = await response.json().catch(() => null);
  if (response.status === 503 && typeof payload?.detail === "string") return new Error(payload.detail);
  return new Error(`Reminder request failed (HTTP ${response.status}). Check the FastAPI terminal for the error.`);
}

export default function DeadlineReminders({
  token, onOpenTicket,
}: {
  token: string;
  onOpenTicket: (id: string, trigger: HTMLButtonElement) => void;
}) {
  const [reminders, setReminders] = useState<Reminder[] | null>(null);
  const [checking, setChecking] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (checking) return;
    const abort = new AbortController();
    let loading = false;
    async function load() {
      if (loading) return;
      loading = true;
      try {
        const response = await fetch("/api/local/deadline-reminders", {
          headers: { Authorization: `Bearer ${token}` },
          signal: abort.signal,
        });
        if (!response.ok) throw await reminderError(response);
        const items: Reminder[] = await response.json();
        if (!abort.signal.aborted) setReminders(items);
      } catch (failure) {
        if (!abort.signal.aborted) setError(failure instanceof Error ? failure.message : "Couldn’t load reminders.");
      } finally {
        loading = false;
      }
    }
    void load();
    const refresh = window.setInterval(() => { void load(); }, 30_000);
    return () => {
      window.clearInterval(refresh);
      abort.abort();
    };
  }, [token, checking]);

  async function runCheck() {
    if (checking) return;
    setChecking(true);
    setError("");
    setMessage("");
    try {
      const response = await fetch("/api/local/deadline-reminders/check", {
        method: "POST",
        headers: { Authorization: `Bearer ${token}` },
      });
      if (!response.ok) throw await reminderError(response);
      const result: { created_count: number; reminders: Reminder[] } = await response.json();
      setReminders(result.reminders);
      setMessage(result.created_count === 0 ? "No new reminders." :
        `${result.created_count} new ${result.created_count === 1 ? "reminder" : "reminders"}.`);
    } catch (failure) {
      setError(failure instanceof Error ? failure.message : "Couldn’t run the reminder check.");
    } finally {
      setChecking(false);
    }
  }

  return (
    <section className="panel reminder-panel" aria-labelledby="deadline-reminder-heading">
      <div className="form-row reminder-toolbar">
        <h2 id="deadline-reminder-heading">Deadline reminders</h2>
        <button type="button" disabled={checking || (reminders === null && !error)} onClick={runCheck}>
          {checking ? "Checking…" : "Check for reminders"}
        </button>
      </div>
      {message && <p role="status">{message}</p>}
      {error && <p role="alert">{error}</p>}
      {reminders === null && !error && <p role="status">Loading reminders…</p>}
      {reminders?.length === 0 && !message && <p>No deadline reminders yet.</p>}
      {!!reminders?.length && <ul>
        {reminders.map(reminder => <li key={`${reminder.ticket_id}:${reminder.cycle_no}`}>
          <button type="button" className="ticket-link"
            onClick={event => onOpenTicket(reminder.ticket_id, event.currentTarget)}>{reminder.title}</button>
          {" · "}Deadline at time of reminder <time dateTime={reminder.due_at}>
            {new Date(reminder.due_at).toLocaleString()}
          </time>
        </li>)}
      </ul>}
    </section>
  );
}
