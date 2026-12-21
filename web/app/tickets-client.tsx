"use client";

import { Grid, GridColumn, type GridCustomCellProps } from "@progress/kendo-react-grid";
import { useEffect, useRef, useState, type FormEvent } from "react";

import DeadlineEscalations from "./deadline-escalations";
import DeadlineReminders from "./deadline-reminders";
import NewTicketForm, { type SavedTicket } from "./new-ticket-form";

import TicketDetails from "./ticket-details";
import { priorityLabels as priorities, statusLabels as labels } from "./ticket-labels";

type Role = "requester" | "agent" | "admin";
type Status = keyof typeof labels;
type Ticket = {
  id: string;
  title: string;
  status: Status;
  priority: "low" | "normal" | "high" | null;
  updated_at: string;
  is_overdue: boolean;
};
type TicketPage = { items: Ticket[]; total: number };

const pageSize = 25;

function ticketFilters(search: string, status: Status | "", overdueOnly: boolean) {
  const query = new URLSearchParams();
  if (search) query.set("q", search);
  if (status) query.set("status", status);
  if (overdueOnly) query.set("overdue_only", "true");
  return query;
}

function TicketStatus({ status, is_overdue }: Pick<Ticket, "status" | "is_overdue">) {
  return <span className="status-group">
    <span className="status" data-status={status}>{labels[status]}</span>
    {is_overdue && <span className="status overdue">Overdue</span>}
  </span>;
}

function StatusCell({ dataItem, tdProps }: GridCustomCellProps) {
  return <td {...tdProps}><TicketStatus {...dataItem as Ticket} /></td>;
}

export default function TicketsPage({ useKendo }: { useKendo: boolean }) {
  const [draft, setDraft] = useState("");
  const [token, setToken] = useState("");
  const [viewer, setViewer] = useState<{ id: string; role: Role } | null>(null);
  const role = viewer?.role;
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<Status | "">("");
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [result, setResult] = useState<TicketPage | null>(null);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");
  const exportRequest = useRef<AbortController | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [saved, setSaved] = useState<SavedTicket | null>(null);
  const newTicketButton = useRef<HTMLButtonElement>(null);
  const detailTrigger = useRef<HTMLButtonElement>(null);
  const [selectedTicket, setSelectedTicket] = useState<string | null>(null);

  function openDetails(id: string, trigger: HTMLButtonElement) {
    detailTrigger.current = trigger;
    setSelectedTicket(id);
  }

  function closeDetails() {
    setSelectedTicket(null);
    const trigger = detailTrigger.current;
    if (trigger?.isConnected) trigger.focus();
    else newTicketButton.current?.focus();
    detailTrigger.current = null;
  }

  function titleButton(ticket: Pick<Ticket, "id" | "title">) {
    return <button className="ticket-link" type="button"
      aria-expanded={selectedTicket === ticket.id}
      onClick={event => openDetails(ticket.id, event.currentTarget)}>{ticket.title}</button>;
  }

  useEffect(() => {
    if (!token) return;
    const abort = new AbortController();
    const query = ticketFilters(search, status, overdueOnly);
    query.set("page", String(page));
    query.set("page_size", String(pageSize));

    async function load() {
      try {
        const options = { headers: { Authorization: `Bearer ${token}` }, signal: abort.signal };
        const [response, profileResponse] = await Promise.all([
          fetch(`/api/local/tickets?${query}`, options),
          fetch("/api/local/me", options),
        ]);
        if (abort.signal.aborted) return;
        if (!response.ok) {
          setError(response.status === 401 ? "This token is invalid or expired. Try a fresh token from the API terminal." :
            response.status === 403 ? "This local account is unavailable." :
              "Couldn’t load tickets. Check that the local API and PostgreSQL are running.");
          return;
        }
        if (!profileResponse.ok) {
          setError("Couldn’t load your account. Make sure the local API has been restarted.");
          return;
        }
        const data: TicketPage = await response.json();
        const profile: { id: string; role: Role } = await profileResponse.json();
        if (!abort.signal.aborted) {
          setViewer(profile);
          setResult(data);
        }
      } catch {
        if (!abort.signal.aborted) setError("Couldn’t load tickets. Try again.");
      }
    }

    void load();
    return () => abort.abort();
  }, [token, search, status, overdueOnly, page, refresh]);

  useEffect(() => () => exportRequest.current?.abort(), []);

  async function exportTickets() {
    if (exportRequest.current) return;
    const controller = new AbortController();
    exportRequest.current = controller;
    setExporting(true);
    setExportError("");

    try {
      const query = ticketFilters(search, status, overdueOnly);
      const response = await fetch(`/api/local/tickets/export.xlsx?${query}`, {
        headers: { Authorization: `Bearer ${token}` },
        signal: controller.signal,
      });
      if (!response.ok) {
        const data = await response.json();
        if (controller.signal.aborted) return;
        setExportError(typeof data.detail === "string" ? data.detail : "Couldn’t export these tickets.");
        return;
      }

      const workbook = await response.blob();
      if (controller.signal.aborted) return;
      const url = URL.createObjectURL(workbook);
      const download = document.createElement("a");
      download.href = url;
      download.download = "helpdesk-tickets.xlsx";
      document.body.append(download);
      download.click();
      download.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1_000);
    } catch {
      if (!controller.signal.aborted) setExportError("Couldn’t download the workbook. Try again.");
    } finally {
      if (exportRequest.current === controller) {
        exportRequest.current = null;
        setExporting(false);
      }
    }
  }

  function clearResults() {
    setResult(null);
    setError("");
    setExportError("");
  }

  function changeSearch(value: string) {
    const next = value.trim();
    if (next === search && page === 1) return;
    clearResults();
    setSearch(next);
    setPage(1);
  }

  function connect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft.trim()) return;
    clearResults();
    setPage(1);
    setSearchDraft("");
    setSearch("");
    setStatus("");
    setOverdueOnly(false);
    setToken(draft.trim());
    setDraft("");
    setRefresh(refresh + 1);
  }

  function closeForm() {
    setShowForm(false);
    newTicketButton.current?.focus();
  }

  function showSavedTicket(ticket: SavedTicket) {
    closeForm();
    setSaved(ticket);
    clearResults();
    setPage(1);
    setSearchDraft("");
    setSearch("");
    setStatus("");
    setOverdueOnly(false);
    setRefresh(value => value + 1);
  }

  function changePage(next: number) {
    clearResults();
    setPage(next);
  }

  return (
    <>
      <header className="shell"><span className="brand-mark" aria-hidden="true">H</span> HelpDesk Lite</header>
      <main>
        <div className="heading">
          <div>
            <h1>{role === "admin" ? "Admin Queue" : role === "agent" ? "Ticket Queue" : "My Tickets"}</h1>
            <p>{role === "admin" ? "Review support tickets and overdue escalations." :
              role === "agent" ? "View tickets routed to your team or assigned to you." :
              "Track your campus IT requests and their status."}</p>
          </div>
          {token && <div className="form-row">
            {role === "requester" && <button ref={newTicketButton} className="primary" type="button" aria-expanded={showForm}
              onClick={() => { setSaved(null); setShowForm(true); }}>New Ticket</button>}
            <button type="button" onClick={() => {
              exportRequest.current?.abort();
              exportRequest.current = null;
              setExporting(false);
              setToken("");
              setViewer(null);
              setShowForm(false);
              setSaved(null);
              setSelectedTicket(null);
              detailTrigger.current = null;
              clearResults();
            }}>Switch account</button>
          </div>}
        </div>
        {saved && <p className="ticket-success" role="status">
          Ticket submitted. {titleButton(saved)} · Open · {saved.id}
        </p>}
        {token && showForm && <NewTicketForm token={token} onCancel={closeForm} onSaved={showSavedTicket} />}
        {token && selectedTicket && <TicketDetails key={selectedTicket} id={selectedTicket}
          token={token} viewer={viewer} onClose={closeDetails} onChanged={() => setRefresh(value => value + 1)}
          onOpenRelated={setSelectedTicket} onFollowupSaved={ticket => {
            showSavedTicket(ticket);
            setSelectedTicket(ticket.id);
          }} />}
        {token && role === "agent" && <DeadlineReminders token={token} onOpenTicket={openDetails} />}
        {token && role === "admin" && <DeadlineEscalations token={token} onOpenTicket={openDetails} refresh={refresh} />}
        {!token ? (
          <form className="panel sign-in" onSubmit={connect}>
            <h2>Connect a local account</h2>
            <p>Use a Maya, Leo, Jo, or Ari token printed in the FastAPI terminal.</p>
            <label htmlFor="local-token">Local Swagger token</label>
            <div className="form-row">
              <input id="local-token" type="password" autoComplete="off" value={draft} onChange={event => setDraft(event.target.value)} required />
              <button className="primary" type="submit">View tickets</button>
            </div>
          </form>
        ) : (
          <section className="panel" aria-label="Ticket list">
            <form className="ticket-search form-row" role="search" aria-label="Ticket search" onSubmit={event => {
              event.preventDefault();
              changeSearch(searchDraft);
            }}>
              <label className="sr-only" htmlFor="ticket-search">Search tickets</label>
              <input id="ticket-search" type="search" value={searchDraft} maxLength={120}
                placeholder="Title, description, or ticket ID"
                onChange={event => setSearchDraft(event.target.value)} />
              <button type="submit">Search</button>
              {(searchDraft || search) && <button type="button" onClick={() => {
                setSearchDraft("");
                changeSearch("");
              }}>Clear search</button>}
            </form>
            <div className="toolbar">
              <label>Status <select value={status} onChange={event => { clearResults(); setPage(1); setStatus(event.target.value as Status | ""); }}>
                <option value="">All statuses</option>
                {Object.entries(labels).map(([key, label]) => <option key={key} value={key}>{label}</option>)}
              </select></label>
              <label className="form-row">
                <input type="checkbox" checked={overdueOnly} onChange={event => {
                  clearResults();
                  setPage(1);
                  setOverdueOnly(event.target.checked);
                }} />
                Overdue only
              </label>
              <button type="button" onClick={() => { clearResults(); setRefresh(refresh + 1); }}>Refresh</button>
            </div>
            {error ? <p className="notice" role="alert">{error}</p> : !result ?
              <p className="notice" role="status">Loading tickets…</p> : result.items.length === 0 ?
                <p className="notice" role="status">{search ? "No tickets match your search and filters." :
                  overdueOnly ? "No overdue tickets match this filter." : "No tickets match this filter."}</p> : (
                  <div className="table-scroll">
                    {useKendo ? <Grid data={result.items.map(ticket => ({
                      ...ticket,
                      priorityLabel: ticket.priority ? priorities[ticket.priority] : "Awaiting triage",
                      updatedLabel: new Date(ticket.updated_at).toLocaleString(),
                    }))} dataItemKey="id">
                      <GridColumn field="title" title="Ticket" cells={{ data: ({ dataItem, tdProps }: GridCustomCellProps) =>
                        <td {...tdProps}>{titleButton(dataItem as Ticket)}</td> }} />
                      <GridColumn field="status" title="Status" cells={{ data: StatusCell }} />
                      <GridColumn field="priorityLabel" title="Priority" />
                      <GridColumn field="updatedLabel" title="Updated" />
                    </Grid> : (
                      <table className="ticket-table">
                        <thead><tr>
                          <th scope="col">Ticket</th><th scope="col">Status</th>
                          <th scope="col">Priority</th><th scope="col">Updated</th>
                        </tr></thead>
                        <tbody>{result.items.map(ticket => <tr key={ticket.id}>
                          <th scope="row">{titleButton(ticket)}</th>
                          <td><TicketStatus status={ticket.status} is_overdue={ticket.is_overdue} /></td>
                          <td>{ticket.priority ? priorities[ticket.priority] : "Awaiting triage"}</td>
                          <td>{new Date(ticket.updated_at).toLocaleString()}</td>
                        </tr>)}</tbody>
                      </table>
                    )}
                  </div>
                )}
            {exportError && <p className="notice" role="alert">{exportError}</p>}
            {result && <div className="paging">
              <span role="status">{result.total} {result.total === 1 ? "ticket" : "tickets"}</span>
              <div>
                <button type="button" disabled={exporting} onClick={exportTickets}>
                  {exporting ? "Exporting…" : "Export to Excel"}
                </button>
                <button type="button" disabled={page === 1} onClick={() => changePage(page - 1)}>Previous</button>
                <button type="button" disabled={page * pageSize >= result.total} onClick={() => changePage(page + 1)}>Next</button>
              </div>
            </div>}
          </section>
        )}
      </main>
    </>
  );
}
