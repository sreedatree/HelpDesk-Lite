"use client";

import { useEffect, useRef, useState } from "react";
import { statusLabels } from "./ticket-labels";
import { scrollTableWithKeyboard } from "./table-keyboard";

type ArchivedTicket = { id: string; title: string; status: keyof typeof statusLabels;
  version: number; archived_at: string; archived_by: string | null };
type ArchivePage = { items: ArchivedTicket[]; has_next: boolean };

export default function TicketArchive({ token, onExit }: { token: string; onExit: () => void }) {
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [data, setData] = useState<{ page: number; refresh: number; result?: ArchivePage; error?: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState("");
  const [failure, setFailure] = useState("");
  const pending = useRef<AbortController | null>(null);
  const current = data?.page === page && data.refresh === refresh ? data : null;

  useEffect(() => {
    const abort = new AbortController();
    async function load() {
      try {
        const response = await fetch(`/api/local/tickets/archived?page=${page}`, {
          headers: { Authorization: `Bearer ${token}` }, signal: abort.signal, cache: "no-store",
        });
        const payload = await response.json();
        if (!response.ok) throw new Error(typeof payload.detail === "string" ? payload.detail : "Could not load archived tickets.");
        if (!abort.signal.aborted) setData({ page, refresh, result: payload });
      } catch (error) {
        if (!abort.signal.aborted) setData({ page, refresh, error: error instanceof Error ? error.message : "Could not load archived tickets." });
      }
    }
    void load();
    return () => abort.abort();
  }, [token, page, refresh]);

  useEffect(() => () => pending.current?.abort(), []);

  async function restore(ticket: ArchivedTicket) {
    if (pending.current || !window.confirm(`Restore "${ticket.title}" to normal ticket results?`)) return;
    const abort = new AbortController();
    pending.current = abort;
    setBusy(ticket.id);
    setMessage("");
    setFailure("");
    try {
      const response = await fetch(`/api/local/tickets/${ticket.id}/restore`, {
        method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        signal: abort.signal, body: JSON.stringify({ version: ticket.version }),
      });
      const payload = await response.json();
      if (!response.ok) throw new Error(typeof payload.detail === "string" ? payload.detail : "Could not confirm restoration.");
      if (!abort.signal.aborted) {
        setMessage(`Restored "${ticket.title}".`);
        setPage(1);
      }
    } catch (error) {
      if (!abort.signal.aborted) setFailure(error instanceof Error ? error.message : "Could not confirm restoration.");
    } finally {
      pending.current = null;
      if (!abort.signal.aborted) { setBusy(null); setRefresh(value => value + 1); }
    }
  }

  return <section className="panel ticket-details">
    <div className="heading"><h1>Archived tickets</h1>
      <button type="button" onClick={onExit} disabled={busy !== null}>Back to tickets</button></div>
    <p>Archived tickets are hidden from normal results. Restoring returns them with their previous status and history intact.</p>
    <button type="button" disabled={busy !== null} onClick={() => setRefresh(n => n + 1)}>Refresh archive</button>
    {message && <p role="status">{message}</p>}
    {failure && <p role="alert">{failure}</p>}
    {!current && <p role="status">Loading archived tickets…</p>}
    {current?.error && <p role="alert">{current.error}</p>}
    {current?.result?.items.length === 0 && <p>No archived tickets on this page.</p>}
    {current?.result && current.result.items.length > 0 && <div className="table-scroll" role="region" aria-label="Archived tickets table" tabIndex={0} onKeyDown={scrollTableWithKeyboard}><table className="ticket-table">
      <thead><tr><th scope="col">Ticket</th><th scope="col">Status</th><th scope="col">Archived at</th>
        <th scope="col">Archived by</th><th scope="col">Action</th></tr></thead>
      <tbody>{current.result.items.map(ticket => <tr key={ticket.id}>
        <td><strong>{ticket.title}</strong><p className="ticket-description">{ticket.id}</p></td><td>{statusLabels[ticket.status]}</td>
        <td><time dateTime={ticket.archived_at}>{new Date(ticket.archived_at).toLocaleString()}</time></td>
        <td>{ticket.archived_by ?? "Not recorded"}</td>
        <td><button type="button" disabled={busy !== null} onClick={() => void restore(ticket)}>
          {busy === ticket.id ? "Restoring…" : "Restore ticket"}</button></td>
      </tr>)}</tbody>
    </table></div>}
    <div className="paging"><span>Page {page}</span><div>
      <button type="button" disabled={busy !== null || page === 1} onClick={() => setPage(n => n - 1)}>Previous</button>
      <button type="button" disabled={busy !== null || !current?.result?.has_next} onClick={() => setPage(n => n + 1)}>Next</button>
    </div></div>
  </section>;
}
