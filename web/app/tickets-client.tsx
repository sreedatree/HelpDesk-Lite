"use client";

import { Grid, GridColumn, type GridCustomCellProps } from "@progress/kendo-react-grid";
import { useEffect, useRef, useState, useTransition, type FormEvent } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useWorkspaceSession, type Viewer } from "./workspace-session";

import OperationalCounts from "./operational-counts";
import DeadlineEscalations from "./deadline-escalations";
import DeadlineReminders from "./deadline-reminders";
import NewTicketForm, { type SavedTicket } from "./new-ticket-form";

import { scrollTableWithKeyboard } from "./table-keyboard";
import { priorityLabels as priorities, statusLabels as labels } from "./ticket-labels";

import { sortLabels, ticketFilters, readTicketQuery, queuePath, lastTicketPage, operationalCountQuery,
  type Status, type PriorityFilter, type TicketSort, type TicketQuery, type CountFilter } from "./ticket-query";

type Ticket = {
  id: string;
  title: string;
  status: Status;
  priority: "low" | "normal" | "high" | null;
  updated_at: string;
  is_overdue: boolean;
  assignee_id: string | null;
};
type TicketPage = { items: Ticket[]; total: number };
type FilterOption = { id: string; name: string };

const pageSize = 25;
const searchDelayMs = 250;

function TicketStatus({ status, is_overdue }: Pick<Ticket, "status" | "is_overdue">) {
  return <span className="status-group">
    <span className="status" data-status={status}>{labels[status]}</span>
    {is_overdue && <span className="status overdue">Overdue</span>}
  </span>;
}

function StatusCell({ dataItem, tdProps }: GridCustomCellProps) {
  return <td {...tdProps}><TicketStatus {...dataItem as Ticket} /></td>;
}

export default function TicketsPage() {
  const { token, viewer, useKendo, entraConfig, setViewer, deny, rememberQueue, takeQueueFocus } = useWorkspaceSession();
  const role = viewer?.role;
  const router = useRouter();
  const pathname = usePathname();
  // This component mounts only after the shared session has verified an account.
  const searchParams = useSearchParams();
  const [initial] = useState(() => readTicketQuery(new URLSearchParams(searchParams.toString())));
  const [searchDraft, setSearchDraft] = useState(initial.search);
  const [search, setSearch] = useState(initial.search);
  const [status, setStatus] = useState<Status | "">(initial.status);
  const [priority, setPriority] = useState<PriorityFilter | "">(initial.priority);
  const [teamId, setTeamId] = useState(initial.teamId);
  const [teamOptions, setTeamOptions] = useState<FilterOption[]>([]);
  const [categoryId, setCategoryId] = useState(initial.categoryId);
  const [categoryOptions, setCategoryOptions] = useState<FilterOption[]>([]);
  const [requesterId, setRequesterId] = useState(initial.requesterId);
  const [assigneeId, setAssigneeId] = useState(initial.assigneeId);
  const [requesterOptions, setRequesterOptions] = useState<FilterOption[]>([]);
  const [assigneeOptions, setAssigneeOptions] = useState<FilterOption[]>([]);
  const [filterOptionsError, setFilterOptionsError] = useState("");
  const [updatedFrom, setUpdatedFrom] = useState(initial.updatedFrom);
  const [updatedTo, setUpdatedTo] = useState(initial.updatedTo);
  const [dateDraftFrom, setDateDraftFrom] = useState(initial.updatedFrom);
  const [dateDraftTo, setDateDraftTo] = useState(initial.updatedTo);
  const [showDates, setShowDates] = useState(false);
  const dateRangeInvalid = Boolean(dateDraftFrom && dateDraftTo && dateDraftFrom > dateDraftTo);
  const hasDateRange = Boolean(updatedFrom || updatedTo);
  const [overdueOnly, setOverdueOnly] = useState(initial.overdueOnly);
  const [sort, setSort] = useState<TicketSort>(initial.sort);
  const [page, setPage] = useState(initial.page);
  const searchPending = searchDraft.trim() !== search;
  const hasFilters = Boolean(search || status || priority || teamId || categoryId || requesterId || assigneeId || hasDateRange || overdueOnly);
  const [refresh, setRefresh] = useState(0);
  const [result, setResult] = useState<TicketPage | null>(null);
  const [error, setError] = useState("");
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState("");
  const exportRequest = useRef<AbortController | null>(null);
  const [showForm, setShowForm] = useState(false);
  const [saved, setSaved] = useState<SavedTicket | null>(null);
  const newTicketButton = useRef<HTMLButtonElement>(null);
  const leavingQueue = useRef(false);
  const [navigationPending, startNavigation] = useTransition();
  // If a navigation is superseded and the queue stays mounted, allow search again.
  useEffect(() => {
    if (!navigationPending) leavingQueue.current = false;
  }, [navigationPending]);
  function openDetails(id: string, trigger: HTMLButtonElement) {
    if (leavingQueue.current) return;
    // A delayed search must not replace the history entry while Next is opening a ticket.
    leavingQueue.current = true;
    const state = { search, status, priority, teamId, categoryId, requesterId, assigneeId,
      updatedFrom, updatedTo, overdueOnly, sort, page };
    const path = queuePath(pathname, state);
    // Store the actual applied queue, not a pending debounced input.
    rememberQueue(path, trigger.dataset.returnFocus ?? id);
    startNavigation(() => router.push(`/tickets/${encodeURIComponent(id)}`));
  }

  useEffect(() => {
    if (!result) return;
    const id = takeQueueFocus();
    if (!id) return;
    const trigger = Array.from(document.querySelectorAll<HTMLButtonElement>("[data-return-focus]"))
      .find(button => button.dataset.returnFocus === id);
    (trigger ?? document.getElementById("main-content"))?.focus();
  }, [result, takeQueueFocus]);

  function titleButton(ticket: Pick<Ticket, "id" | "title">) {
    return <button className="ticket-link" type="button"
      data-return-focus={ticket.id}
      onClick={event => openDetails(ticket.id, event.currentTarget)}>{ticket.title}</button>;
  }

  function assignmentCell(ticket: Ticket) {
    const name = ticket.assignee_id
      ? assigneeOptions.find(person => person.id === ticket.assignee_id)?.name ?? "Assigned"
      : "Unassigned";
    return <div className="status-group">
      <span>{name}</span>
      {ticket.status !== "closed" && <button type="button" className="ticket-link"
        aria-label={`${ticket.assignee_id ? "Reassign" : "Assign"} ${ticket.title}`}
        data-return-focus={`assign-${ticket.id}`}
        onClick={event => openDetails(ticket.id, event.currentTarget)}>{ticket.assignee_id ? "Reassign" : "Assign"}</button>}
    </div>;
  }

  useEffect(() => {
    if (!token) return;
    const abort = new AbortController();
    const query = ticketFilters({ search, status, overdueOnly, priority, teamId, categoryId, requesterId, assigneeId, updatedFrom, updatedTo, sort, page });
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
          if (response.status === 401 || response.status === 403) {
            setResult(null);
            deny(response.status === 401 ? (entraConfig ? "Microsoft access was denied or expired. Sign out and sign in again." : "This token is invalid or expired. Try a fresh token from the API terminal.") : "This account is unavailable.");
          }
          setError(response.status === 401 ? (entraConfig ? "Microsoft access was denied or expired. Sign out and sign in again." : "This token is invalid or expired. Try a fresh token from the API terminal.") :
            response.status === 403 ? "This account is unavailable." :
              "Couldn’t load tickets. Check that the local API and PostgreSQL are running.");
          return;
        }
        if (!profileResponse.ok) {
          setResult(null); deny("Couldn’t load your account. Make sure the local API has been restarted.");
          setError("Couldn’t load your account. Make sure the local API has been restarted.");
          return;
        }
        const data: TicketPage = await response.json();
        const profile: Viewer = await profileResponse.json();
        if (!abort.signal.aborted) {
          setViewer(profile);
          const lastPage = lastTicketPage(data.total, pageSize);
          if (page > lastPage) {
            setResult(null);
            setPage(lastPage);
          } else {
            setResult(data);
          }
        }
      } catch {
        if (!abort.signal.aborted) setError("Couldn’t load tickets. Try again.");
      }
    }

    void load();
    return () => abort.abort();
  }, [token, search, status, overdueOnly, priority, teamId, categoryId, requesterId, assigneeId, updatedFrom, updatedTo, sort, page, refresh, deny, entraConfig, setViewer]);

  // Replace rather than push history entries so typing does not create a
  // browser Back entry for every keystroke. Only applied query state is saved.
  useEffect(() => {
    if (!token || leavingQueue.current || (pathname !== "/" && pathname !== "/tickets") || window.location.pathname !== pathname) return;
    const path = queuePath(pathname, {
      search, status, priority, teamId, categoryId, requesterId, assigneeId,
      updatedFrom, updatedTo, overdueOnly, sort, page,
    });
    if (path !== window.location.pathname + window.location.search) {
      window.history.replaceState(null, "", path);
    }
    rememberQueue(path);
  }, [pathname, rememberQueue, token, navigationPending, search, status, priority, teamId, categoryId, requesterId, assigneeId,
    updatedFrom, updatedTo, overdueOnly, sort, page, refresh]);

  useEffect(() => {
    if (!token) return;
    function restoreNavigation() {
      if (window.location.pathname !== pathname) return;
      restoreQueueState(readTicketQuery(new URLSearchParams(window.location.search)));
      setResult(null);
      setError("");
      setExportError("");
      setRefresh(value => value + 1);
    }
    window.addEventListener("popstate", restoreNavigation);
    return () => window.removeEventListener("popstate", restoreNavigation);
  }, [token, pathname]);

  // Filter choices cover the whole authorized queue, independent of the
  // current search, filters or page. Reload on account/queue refresh only.
  useEffect(() => {
    if (!token) return;
    const abort = new AbortController();
    async function loadOptions() {
      try {
        const response = await fetch("/api/local/tickets/filter-options", {
          headers: { Authorization: `Bearer ${token}` },
          signal: abort.signal,
        });
        if (!response.ok) throw new Error("Filter options unavailable");
        const data: { teams: FilterOption[]; categories: FilterOption[]; requesters: FilterOption[]; assignees: FilterOption[] } = await response.json();
        if (![data.teams, data.categories, data.requesters, data.assignees].every(Array.isArray)) throw new Error("Old filter options response");
        if (!abort.signal.aborted) {
          setTeamOptions(data.teams);
          setCategoryOptions(data.categories);
          setRequesterOptions(data.requesters);
          setAssigneeOptions(data.assignees);
          setFilterOptionsError("");
        }
      } catch {
        if (!abort.signal.aborted) {
          setTeamOptions([]);
          setCategoryOptions([]);
          setRequesterOptions([]);
          setAssigneeOptions([]);
          setFilterOptionsError("Filter options could not load. Restart the API and check migrations 0005, 0017 and 0018, then Refresh.");
        }
      }
    }
    void loadOptions();
    return () => abort.abort();
  }, [token, refresh]);

  // Apply the last typed value after a short pause. Cleanup cancels obsolete
  // timers; the ticket request effect aborts obsolete network responses.
  useEffect(() => {
    if (!token || !searchPending || navigationPending || leavingQueue.current) return;
    const timer = window.setTimeout(() => {
      if (leavingQueue.current) return;
      setResult(null);
      setError("");
      setExportError("");
      setSearch(searchDraft.trim());
      setPage(1);
    }, searchDelayMs);
    return () => window.clearTimeout(timer);
  }, [token, searchDraft, searchPending, navigationPending]);

  useEffect(() => () => exportRequest.current?.abort(), []);

  async function exportTickets() {
    if (exportRequest.current || searchPending) return;
    const controller = new AbortController();
    exportRequest.current = controller;
    setExporting(true);
    setExportError("");

    try {
      const query = ticketFilters({ search, status, overdueOnly, priority, teamId, categoryId, requesterId, assigneeId, updatedFrom, updatedTo, sort, page });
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

  function updateSearchDraft(value: string) {
    setSearchDraft(value);
    // Clearing with Backspace, the native clear control, or Clear search
    // restores the current filtered queue immediately, without a timeout.
    if (!value.trim()) changeSearch("");
  }

  function prepareFilterChange() {
    clearResults();
    setSearch(searchDraft.trim());
    setPage(1);
  }

  function resetDateRange() {
    setUpdatedFrom("");
    setUpdatedTo("");
    setDateDraftFrom("");
    setDateDraftTo("");
    setShowDates(false);
  }

  function applyDateRange(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (dateRangeInvalid) return;
    if (updatedFrom !== dateDraftFrom || updatedTo !== dateDraftTo) {
      prepareFilterChange();
      setUpdatedFrom(dateDraftFrom);
      setUpdatedTo(dateDraftTo);
    }
    setShowDates(false);
  }

  function restoreQueueState(state: TicketQuery) {
    setSearchDraft(state.search);
    setSearch(state.search);
    setStatus(state.status);
    setPriority(state.priority);
    setTeamId(state.teamId);
    setCategoryId(state.categoryId);
    setRequesterId(state.requesterId);
    setAssigneeId(state.assigneeId);
    setUpdatedFrom(state.updatedFrom);
    setUpdatedTo(state.updatedTo);
    setDateDraftFrom(state.updatedFrom);
    setDateDraftTo(state.updatedTo);
    setShowDates(false);
    setOverdueOnly(state.overdueOnly);
    setSort(state.sort);
    setPage(state.page);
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
    setPriority("");
    setTeamId("");
    setCategoryId("");
    setRequesterId("");
    setAssigneeId("");
    resetDateRange();
    setOverdueOnly(false);
    setRefresh(value => value + 1);
  }

  function selectOperationalCount(filter: CountFilter) {
    restoreQueueState(operationalCountQuery(filter, sort));
    setSaved(null);
    clearResults();
    setRefresh(n => n + 1);
    requestAnimationFrame(() => document.getElementById("ticket-search")?.focus());
  }

  function changePage(next: number) {
    clearResults();
    setPage(next);
  }

  return (
    <>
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
          </div>}
        </div>
        {token && role === "admin" && <OperationalCounts token={token} refresh={refresh}
          onSelect={selectOperationalCount} onRefresh={() => { clearResults(); setRefresh(n => n + 1); }} />}
        {saved && <p className="ticket-success" role="status">
          Ticket submitted. {titleButton(saved)} · Open · {saved.id}
        </p>}
        {token && showForm && <NewTicketForm token={token} onCancel={closeForm} onSaved={showSavedTicket} />}
        {token && role === "agent" && <DeadlineReminders token={token} onOpenTicket={openDetails} />}
        {token && role === "admin" && <DeadlineEscalations token={token} onOpenTicket={openDetails} refresh={refresh} />}
          <section className="panel" aria-label="Ticket list">
            <form className="ticket-search form-row" role="search" aria-label="Ticket search" onSubmit={event => {
              event.preventDefault();
              changeSearch(searchDraft);
            }}>
              <label className="sr-only" htmlFor="ticket-search">Search tickets</label>
              <input id="ticket-search" type="search" value={searchDraft} maxLength={120}
                placeholder="Title, description, or ticket ID"
                onChange={event => updateSearchDraft(event.target.value)} />
              {(searchDraft || search) && <button type="button" onClick={() => {
                updateSearchDraft("");
              }}>Clear search</button>}
            </form>
            <div className="toolbar search-toolbar">
              <div className="search-filters" role="group" aria-label="Search filters">
                <select className="filter-chip" data-active={Boolean(status)} aria-label="Status filter" value={status}
                  onChange={event => { prepareFilterChange(); setStatus(event.target.value as Status | ""); }}>
                  <option value="">All statuses</option>
                  {Object.entries(labels).map(([key, label]) => <option key={key} value={key}>Status: {label}</option>)}
                </select>
                <select className="filter-chip" data-active={Boolean(priority)} aria-label="Priority filter" value={priority}
                  onChange={event => { prepareFilterChange(); setPriority(event.target.value as PriorityFilter | ""); }}>
                  <option value="">All priorities</option>
                  <option value="awaiting_triage">Priority: Awaiting triage</option>
                  {Object.entries(priorities).map(([key, label]) => <option key={key} value={key}>Priority: {label}</option>)}
                </select>
                <select className="filter-chip" data-active={Boolean(teamId)} aria-label="Team filter" value={teamId}
                  onChange={event => { prepareFilterChange(); setTeamId(event.target.value); }}>
                  <option value="">All teams</option>
                  {teamId && !teamOptions.some(team => team.id === teamId) &&
                    <option value={teamId}>Team: Unavailable</option>}
                  {teamOptions.map(team => <option key={team.id} value={team.id}>Team: {team.name}</option>)}
                </select>
                <select className="filter-chip" data-active={Boolean(categoryId)} aria-label="Category filter" value={categoryId}
                  onChange={event => { prepareFilterChange(); setCategoryId(event.target.value); }}>
                  <option value="">All categories</option>
                  {categoryId && !categoryOptions.some(category => category.id === categoryId) &&
                    <option value={categoryId}>Category: Unavailable</option>}
                  {categoryOptions.map(category => <option key={category.id} value={category.id}>Category: {category.name}</option>)}
                </select>
                <select className="filter-chip" data-active={Boolean(requesterId)} aria-label="Requester filter" value={requesterId}
                  onChange={event => { prepareFilterChange(); setRequesterId(event.target.value); }}>
                  <option value="">All requesters</option>
                  {requesterId && !requesterOptions.some(person => person.id === requesterId) &&
                    <option value={requesterId}>Requester: Unavailable</option>}
                  {requesterOptions.map(person => <option key={person.id} value={person.id}>Requester: {person.name}</option>)}
                </select>
                <select className="filter-chip" data-active={Boolean(assigneeId)} aria-label="Assignee filter" value={assigneeId}
                  onChange={event => { prepareFilterChange(); setAssigneeId(event.target.value); }}>
                  <option value="">All assignees</option>
                  <option value="unassigned">Assignee: Unassigned</option>
                  {assigneeId && assigneeId !== "unassigned" && !assigneeOptions.some(person => person.id === assigneeId) &&
                    <option value={assigneeId}>Assignee: Unavailable</option>}
                  {assigneeOptions.map(person => <option key={person.id} value={person.id}>Assignee: {person.name}</option>)}
                </select>
                <button className="filter-chip" type="button" data-active={hasDateRange}
                  aria-expanded={showDates} aria-controls={showDates ? "updated-date-range" : undefined}
                  onClick={() => {
                    setDateDraftFrom(updatedFrom);
                    setDateDraftTo(updatedTo);
                    setShowDates(value => !value);
                  }}>
                  {hasDateRange ? updatedFrom && updatedTo ? `Updated: ${updatedFrom} to ${updatedTo}`
                    : updatedFrom ? `Updated from ${updatedFrom}` : `Updated through ${updatedTo}` : "Date range"}
                </button>
                <button className="filter-chip" type="button" data-active={overdueOnly} aria-pressed={overdueOnly}
                  onClick={() => { prepareFilterChange(); setOverdueOnly(value => !value); }}>Overdue only</button>
                {(status || priority || teamId || categoryId || requesterId || assigneeId || hasDateRange || overdueOnly) && <button className="clear-filters" type="button" onClick={() => {
                  prepareFilterChange(); setStatus(""); setPriority(""); setTeamId(""); setCategoryId(""); setRequesterId(""); setAssigneeId(""); resetDateRange(); setOverdueOnly(false);
                }}>Clear filters</button>}
              </div>
              <div className="sort-controls">
                <label htmlFor="ticket-sort">Sort by</label>
                <select id="ticket-sort" value={sort} onChange={event => {
                  const value = event.target.value as TicketSort;
                  if (value !== sort) {
                    prepareFilterChange();
                    setSort(value);
                  }
                }}>
                  {Object.entries(sortLabels).map(([value, label]) =>
                    <option value={value} key={value}>{label}</option>)}
                </select>
              </div>
              <button type="button" onClick={() => { if (searchPending) prepareFilterChange(); else clearResults(); setRefresh(value => value + 1); }}>Refresh</button>
            </div>
            {showDates && <form id="updated-date-range" className="date-range" aria-label="Updated date range"
              onSubmit={applyDateRange}>
              <p>Last updated (UTC). Either date can be left blank.</p>
              <div className="date-range-controls">
                <label>From
                  <input type="date" value={dateDraftFrom} min="0001-01-01" max="9999-12-31"
                    onChange={event => setDateDraftFrom(event.target.value)} />
                </label>
                <label>Through
                  <input type="date" value={dateDraftTo} min="0001-01-01" max="9999-12-30"
                    onChange={event => setDateDraftTo(event.target.value)} />
                </label>
                <button className="primary" type="submit" disabled={dateRangeInvalid}>Apply dates</button>
                <button type="button" onClick={() => {
                  if (hasDateRange) prepareFilterChange();
                  resetDateRange();
                }}>Clear dates</button>
              </div>
              {dateRangeInvalid && <p role="alert">Start date must be on or before the end date.</p>}
            </form>}
            {filterOptionsError && <p className="notice" role="status">{filterOptionsError}</p>}
            {searchPending && <p className="notice search-progress" role="status">Updating search results…</p>}
            {result && !error && !searchPending && <div className="ticket-count" role="status">
              <strong>{result.total}</strong> {hasFilters ? "matching " : ""}{result.total === 1 ? "ticket" : "tickets"}
            </div>}
            {error ? <p className="notice" role="alert">{error}</p> : !result ?
              <p className="notice" role="status">Loading tickets…</p> : result.items.length === 0 ?
                <p className="notice" role="status">{search ? "No tickets match your search and filters." :
                  overdueOnly ? "No overdue tickets match this filter." : "No tickets match this filter."}</p> : (
                  <div className="table-scroll" role="region" aria-label="Ticket results table" tabIndex={0} onKeyDown={scrollTableWithKeyboard}>
                    {useKendo ? <Grid data={result.items.map(ticket => ({
                      ...ticket,
                      priorityLabel: ticket.priority ? priorities[ticket.priority] : "Awaiting triage",
                      updatedLabel: new Date(ticket.updated_at).toLocaleString(undefined, { timeZone: "UTC" }),
                    }))} dataItemKey="id">
                      <GridColumn field="title" title="Ticket" cells={{ data: ({ dataItem, tdProps }: GridCustomCellProps) =>
                        <td {...tdProps}>{titleButton(dataItem as Ticket)}</td> }} />
                      <GridColumn field="status" title="Status" cells={{ data: StatusCell }} />
                      <GridColumn field="priorityLabel" title="Priority" />
                      <GridColumn field="updatedLabel" title="Updated (UTC)" />
                      {role === "admin" && <GridColumn field="assignee_id" title="Assignment" cells={{ data: ({ dataItem, tdProps }: GridCustomCellProps) =>
                        <td {...tdProps}>{assignmentCell(dataItem as Ticket)}</td> }} />}
                    </Grid> : (
                      <table className="ticket-table">
                        <thead><tr>
                          <th scope="col">Ticket</th><th scope="col">Status</th>
                          <th scope="col">Priority</th><th scope="col">Updated (UTC)</th>
                          {role === "admin" && <th scope="col">Assignment</th>}
                        </tr></thead>
                        <tbody>{result.items.map(ticket => <tr key={ticket.id}>
                          <th scope="row">{titleButton(ticket)}</th>
                          <td><TicketStatus status={ticket.status} is_overdue={ticket.is_overdue} /></td>
                          <td>{ticket.priority ? priorities[ticket.priority] : "Awaiting triage"}</td>
                          <td>{new Date(ticket.updated_at).toLocaleString(undefined, { timeZone: "UTC" })}</td>
                          {role === "admin" && <td>{assignmentCell(ticket)}</td>}
                        </tr>)}</tbody>
                      </table>
                    )}
                  </div>
                )}
            {exportError && <p className="notice" role="alert">{exportError}</p>}
            {result && <div className="paging">
              <span>{searchPending ? "Updating results…" : result.items.length > 0
                ? `Showing ${(page - 1) * pageSize + 1}–${(page - 1) * pageSize + result.items.length} of ${result.total} ${result.total === 1 ? "ticket" : "tickets"}`
                : `${result.total} ${result.total === 1 ? "ticket" : "tickets"}`}</span>
              <div>
                <button type="button" disabled={exporting || searchPending} onClick={exportTickets}>
                  {exporting ? "Exporting…" : "Export to Excel"}
                </button>
                <button type="button" disabled={page === 1 || searchPending} onClick={() => changePage(page - 1)}>Previous</button>
                <button type="button" disabled={page * pageSize >= result.total || searchPending} onClick={() => changePage(page + 1)}>Next</button>
              </div>
            </div>}
          </section>
    </>
  );
}
