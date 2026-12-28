"use client";

import { Grid, GridColumn, type GridCustomCellProps } from "@progress/kendo-react-grid";
import { useEffect, useRef, useState, useSyncExternalStore, type FormEvent } from "react";
import type { PublicClientApplication } from "@azure/msal-browser";
import { entraSignInError, type EntraBrowserConfig } from "./entra-config";
import { createEntraClient, loginEntra, renewEntra, type EntraSession } from "./entra-session";

import AdminAccounts from "./admin-accounts";
import AdminTeams from "./admin-teams";
import AdminCategories from "./admin-categories";
import TicketArchive from "./ticket-archive";
import OperationalCounts from "./operational-counts";
import DeadlineEscalations from "./deadline-escalations";
import DeadlineReminders from "./deadline-reminders";
import NewTicketForm, { type SavedTicket } from "./new-ticket-form";

import TicketDetails from "./ticket-details";
import { scrollTableWithKeyboard } from "./table-keyboard";
import { priorityLabels as priorities, statusLabels as labels } from "./ticket-labels";

import { defaultSort, sortLabels, ticketFilters, readTicketQuery, queuePath, lastTicketPage, operationalCountQuery,
  type Status, type PriorityFilter, type TicketSort, type TicketQuery, type CountFilter } from "./ticket-query";

type Role = "requester" | "agent" | "admin";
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

function SkipToMain() {
  return <a className="skip-link" href="#main-content" onClick={event => {
    const main = document.getElementById("main-content");
    if (main) {
      event.preventDefault();
      main.focus();
    }
  }}>Skip to main content</a>;
}

function StatusCell({ dataItem, tdProps }: GridCustomCellProps) {
  return <td {...tdProps}><TicketStatus {...dataItem as Ticket} /></td>;
}

const subscribeToHydration = () => () => {};

export default function TicketsPage({ useKendo, entraConfig, attachmentsEnabled }: {
  useKendo: boolean; entraConfig?: EntraBrowserConfig; attachmentsEnabled: boolean;
}) {
  // Server HTML is visible before React can handle input or form submission.
  const hydrated = useSyncExternalStore(subscribeToHydration, () => true, () => false);
  const [entraClient, setEntraClient] = useState<PublicClientApplication | null>(null);
  const [entraSession, setEntraSession] = useState<EntraSession | null>(null);
  const [signInPending, setSignInPending] = useState(false);
  const [signInError, setSignInError] = useState("");
  const sessionRef = useRef<EntraSession | null>(null);
  const loginInProgress = useRef(false);
  useEffect(() => {
    if (!entraConfig) return;
    let cancelled = false;
    try {
      const client = createEntraClient(entraConfig);
      void client.initialize().then(() => {
        if (!cancelled) setEntraClient(client);
      }).catch(() => { if (!cancelled) setSignInError("Microsoft sign-in could not initialize. Reload and try again."); });
    } catch {
      setSignInError(`Open ${entraConfig.origin ?? "http://localhost:3000"} to sign in with Microsoft.`);
    }
    return () => { cancelled = true; };
  }, [entraConfig]);
  const [draft, setDraft] = useState("");
  const [token, setToken] = useState("");
  const [viewer, setViewer] = useState<{ id: string; role: Role } | null>(null);
  const role = viewer?.role;
  const [showAccounts, setShowAccounts] = useState(false);
  const [showTeams, setShowTeams] = useState(false);
  const [showCategories, setShowCategories] = useState(false);
  const [showArchive, setShowArchive] = useState(false);
  const activeView = role === "admin"
    ? showArchive ? "archive" : showCategories ? "categories" : showTeams ? "teams" : showAccounts ? "accounts" : "queue"
    : "queue";
  const previousView = useRef(activeView);
  useEffect(() => {
    if (previousView.current === activeView) return;
    previousView.current = activeView;
    document.getElementById("main-content")?.focus();
  }, [activeView]);
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState<Status | "">("");
  const [priority, setPriority] = useState<PriorityFilter | "">("");
  const [teamId, setTeamId] = useState("");
  const [teamOptions, setTeamOptions] = useState<FilterOption[]>([]);
  const [categoryId, setCategoryId] = useState("");
  const [categoryOptions, setCategoryOptions] = useState<FilterOption[]>([]);
  const [requesterId, setRequesterId] = useState("");
  const [assigneeId, setAssigneeId] = useState("");
  const [requesterOptions, setRequesterOptions] = useState<FilterOption[]>([]);
  const [assigneeOptions, setAssigneeOptions] = useState<FilterOption[]>([]);
  const [filterOptionsError, setFilterOptionsError] = useState("");
  const [updatedFrom, setUpdatedFrom] = useState("");
  const [updatedTo, setUpdatedTo] = useState("");
  const [dateDraftFrom, setDateDraftFrom] = useState("");
  const [dateDraftTo, setDateDraftTo] = useState("");
  const [showDates, setShowDates] = useState(false);
  const dateRangeInvalid = Boolean(dateDraftFrom && dateDraftTo && dateDraftFrom > dateDraftTo);
  const hasDateRange = Boolean(updatedFrom || updatedTo);
  const [overdueOnly, setOverdueOnly] = useState(false);
  const [sort, setSort] = useState<TicketSort>(defaultSort);
  const [page, setPage] = useState(1);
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

  function assignmentCell(ticket: Ticket) {
    const name = ticket.assignee_id
      ? assigneeOptions.find(person => person.id === ticket.assignee_id)?.name ?? "Assigned"
      : "Unassigned";
    return <div className="status-group">
      <span>{name}</span>
      {ticket.status !== "closed" && <button type="button" className="ticket-link"
        aria-label={`${ticket.assignee_id ? "Reassign" : "Assign"} ${ticket.title}`}
        aria-expanded={selectedTicket === ticket.id}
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
          if (response.status === 401 || response.status === 403) { setViewer(null); setResult(null); setSelectedTicket(null); setShowAccounts(false); setShowTeams(false); setShowCategories(false); setShowArchive(false); }
          setError(response.status === 401 ? (entraConfig ? "Microsoft access was denied or expired. Sign out and sign in again." : "This token is invalid or expired. Try a fresh token from the API terminal.") :
            response.status === 403 ? "This account is unavailable." :
              "Couldn’t load tickets. Check that the local API and PostgreSQL are running.");
          return;
        }
        if (!profileResponse.ok) {
          setViewer(null); setResult(null); setSelectedTicket(null); setShowAccounts(false); setShowTeams(false); setShowCategories(false); setShowArchive(false);
          setError("Couldn’t load your account. Make sure the local API has been restarted.");
          return;
        }
        const data: TicketPage = await response.json();
        const profile: { id: string; role: Role } = await profileResponse.json();
        if (!abort.signal.aborted) {
          setViewer(profile);
          if (profile.role !== "admin") { setShowAccounts(false); setShowTeams(false); setShowCategories(false); setShowArchive(false); }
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
  }, [token, search, status, overdueOnly, priority, teamId, categoryId, requesterId, assigneeId, updatedFrom, updatedTo, sort, page, refresh]);

  // Replace rather than push history entries so typing does not create a
  // browser Back entry for every keystroke. Only applied query state is saved.
  useEffect(() => {
    if (!token) return;
    const path = queuePath(window.location.pathname, {
      search, status, priority, teamId, categoryId, requesterId, assigneeId,
      updatedFrom, updatedTo, overdueOnly, sort, page,
    });
    if (path !== window.location.pathname + window.location.search) {
      window.history.replaceState(null, "", path);
    }
  }, [token, search, status, priority, teamId, categoryId, requesterId, assigneeId,
    updatedFrom, updatedTo, overdueOnly, sort, page, refresh]);

  useEffect(() => {
    if (!token) return;
    function restoreNavigation() {
      restoreQueueState(readTicketQuery(new URLSearchParams(window.location.search)));
      setResult(null);
      setError("");
      setExportError("");
      setRefresh(value => value + 1);
    }
    window.addEventListener("popstate", restoreNavigation);
    return () => window.removeEventListener("popstate", restoreNavigation);
  }, [token]);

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
    if (!token || !searchPending) return;
    const timer = window.setTimeout(() => {
      setResult(null);
      setError("");
      setExportError("");
      setSearch(searchDraft.trim());
      setPage(1);
    }, searchDelayMs);
    return () => window.clearTimeout(timer);
  }, [token, searchDraft, searchPending]);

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

  function connect(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!draft.trim() || entraConfig) return;
    connectWithToken(draft.trim());
    setDraft("");
  }

  function connectWithToken(accessToken: string) {
    clearResults();
    // A refresh still requires sign-in. Restore the link only after the
    // user supplies a token; FastAPI scopes every match to that account.
    restoreQueueState(readTicketQuery(new URLSearchParams(window.location.search)));
    setTeamOptions([]);
    setCategoryOptions([]);
    setRequesterOptions([]);
    setAssigneeOptions([]);
    setFilterOptionsError("");
    setToken(accessToken);
    setRefresh(value => value + 1);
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
    setSelectedTicket(null);
    setSaved(null);
    clearResults();
    setRefresh(n => n + 1);
    requestAnimationFrame(() => document.getElementById("ticket-search")?.focus());
  }

  function changePage(next: number) {
    clearResults();
    setPage(next);
  }

  function switchAccount() {
    const previous = sessionRef.current;
    sessionRef.current = null;
    setEntraSession(null);
    if (entraClient && previous) void entraClient.clearCache({ account: previous.account }).catch(() => {});
    exportRequest.current?.abort();
    exportRequest.current = null;
    setExporting(false);
    setToken("");
    // Switching identities deliberately discards the prior account's
    // search and selected people/team IDs from both UI and URL.
    restoreQueueState(readTicketQuery(new URLSearchParams()));
    window.history.replaceState(null, "", window.location.pathname);
    setTeamOptions([]);
    setCategoryOptions([]);
    setRequesterOptions([]);
    setAssigneeOptions([]);
    setFilterOptionsError("");
    setViewer(null);
    setShowForm(false);
    setSaved(null);
    setSelectedTicket(null);
    detailTrigger.current = null;
    clearResults();
    setShowAccounts(false); setShowTeams(false); setShowCategories(false); setShowArchive(false);
  }


  async function signInMicrosoft() {
    if (!entraClient || !entraConfig || loginInProgress.current) return;
    loginInProgress.current = true;
    setSignInPending(true);
    setSignInError("");
    try {
      const result = await loginEntra(entraClient, entraConfig);
      sessionRef.current = result.session;
      setEntraSession(result.session);
      connectWithToken(result.token);
    } catch (error) {
      setSignInError(entraSignInError(error));
    } finally {
      loginInProgress.current = false;
      setSignInPending(false);
    }
  }

  useEffect(() => {
    if (!entraClient || !entraConfig || !entraSession) return;
    let cancelled = false;
    const timeout = window.setTimeout(async () => {
      try {
        const renewed = await renewEntra(entraClient, entraConfig, entraSession);
        if (cancelled || sessionRef.current !== entraSession) return;
        sessionRef.current = renewed.session;
        setEntraSession(renewed.session);
        setToken(renewed.token);
      } catch {
        if (cancelled || sessionRef.current !== entraSession) return;
        switchAccount();
        setSignInError("Your Microsoft session could not renew. Sign in again.");
      }
    }, Math.max(0, entraSession.expiresAt - Date.now() - 60_000));
    const expiry = window.setTimeout(() => {
      if (cancelled || sessionRef.current !== entraSession) return;
      switchAccount();
      setSignInError("Your Microsoft session expired. Sign in again.");
    }, Math.max(0, entraSession.expiresAt - Date.now()));
    return () => { cancelled = true; window.clearTimeout(timeout); window.clearTimeout(expiry); };
  }, [entraClient, entraConfig, entraSession]);

  if (token && role === "admin" && showArchive && viewer) return <>
    <SkipToMain />
    <header className="shell"><span className="brand-mark" aria-hidden="true">H</span> HelpDesk Lite
      {entraConfig && <button type="button" onClick={switchAccount}>Sign out of HelpDesk</button>}</header>
    <main id="main-content" tabIndex={-1}><TicketArchive token={token} onExit={() => { setShowArchive(false); clearResults(); setRefresh(n => n + 1); }} /></main>
  </>;

  if (token && role === "admin" && showCategories && viewer) return <>
    <SkipToMain />
    <header className="shell"><span className="brand-mark" aria-hidden="true">H</span> HelpDesk Lite
      {entraConfig && <button type="button" onClick={switchAccount}>Sign out of HelpDesk</button>}</header>
    <main id="main-content" tabIndex={-1}><AdminCategories token={token} onExit={() => { setShowCategories(false); setShowArchive(false); clearResults(); setRefresh(n => n + 1); }} /></main>
  </>;

  if (token && role === "admin" && showTeams && viewer) return <>
    <SkipToMain />
    <header className="shell"><span className="brand-mark" aria-hidden="true">H</span> HelpDesk Lite
      {entraConfig && <button type="button" onClick={switchAccount}>Sign out of HelpDesk</button>}</header>
    <main id="main-content" tabIndex={-1}><AdminTeams token={token} onExit={() => { setShowTeams(false); setShowCategories(false); setShowArchive(false); clearResults(); setRefresh(n => n + 1); }} /></main>
  </>;

  if (token && role === "admin" && showAccounts && viewer) return <>
    <SkipToMain />
    <header className="shell"><span className="brand-mark" aria-hidden="true">H</span> HelpDesk Lite
      {entraConfig && <button type="button" onClick={switchAccount}>Sign out of HelpDesk</button>}</header>
    <main id="main-content" tabIndex={-1}><AdminAccounts token={token} viewerId={viewer.id} onExit={() => { setShowAccounts(false); setShowTeams(false); setShowCategories(false); setShowArchive(false); clearResults(); setRefresh(n => n + 1); }}
      onSelfChanged={switchAccount} /></main>
  </>;

  return (
    <>
      <SkipToMain />
      <header className="shell"><span className="brand-mark" aria-hidden="true">H</span> HelpDesk Lite</header>
      <main id="main-content" tabIndex={-1}>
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
            {role === "admin" && <button type="button" onClick={() => { setSelectedTicket(null); setShowAccounts(true); }}>Manage accounts</button>}
            {role === "admin" && <button type="button" onClick={() => { setSelectedTicket(null); setShowTeams(true); }}>Manage teams</button>}
            {role === "admin" && <button type="button" onClick={() => { setSelectedTicket(null); setShowCategories(true); }}>Manage categories</button>}
            {role === "admin" && <button type="button" onClick={() => { setSelectedTicket(null); setShowArchive(true); }}>Archived tickets</button>}
            <button type="button" onClick={switchAccount}>{entraConfig ? "Sign out of HelpDesk" : "Switch account"}</button>
          </div>}
        </div>
        {token && role === "admin" && <OperationalCounts token={token} refresh={refresh}
          onSelect={selectOperationalCount} onRefresh={() => { clearResults(); setRefresh(n => n + 1); }} />}
        {saved && <p className="ticket-success" role="status">
          Ticket submitted. {titleButton(saved)} · Open · {saved.id}
        </p>}
        {token && showForm && <NewTicketForm token={token} onCancel={closeForm} onSaved={showSavedTicket} />}
        {token && selectedTicket && <TicketDetails key={selectedTicket} id={selectedTicket}
          attachmentsEnabled={attachmentsEnabled}
          token={token} viewer={viewer} onClose={closeDetails} onArchived={() => { setSelectedTicket(null); setSaved(null); setShowArchive(true); setRefresh(n => n + 1); }} onChanged={() => setRefresh(value => value + 1)}
          onOpenRelated={setSelectedTicket} onFollowupSaved={ticket => {
            showSavedTicket(ticket);
            setSelectedTicket(ticket.id);
          }} />}
        {token && role === "agent" && <DeadlineReminders token={token} onOpenTicket={openDetails} />}
        {token && role === "admin" && <DeadlineEscalations token={token} onOpenTicket={openDetails} refresh={refresh} />}
        {!token ? (entraConfig ? (
          <section className="panel sign-in" aria-label="Microsoft sign-in">
            <h2>Sign in with Microsoft</h2>
            <p>Use an assigned account in our Microsoft Entra directory.</p>
            {signInError && <p role="alert">{signInError}</p>}
            <button className="primary" type="button" disabled={!entraClient || signInPending} onClick={() => void signInMicrosoft()}>
              {signInPending ? "Signing in…" : "Sign in with Microsoft"}
            </button>
          </section>
        ) : (
          <form className="panel sign-in" onSubmit={connect}>
            <h2>Connect a local account</h2>
            <p>Use a Maya, Leo, Jo, Kim, or Ari token printed in the FastAPI terminal. A saved search link will be restored after sign-in.</p>
            <label htmlFor="local-token">Local Swagger token</label>
            <div className="form-row">
              <input id="local-token" type="password" autoComplete="off" value={draft} onChange={event => setDraft(event.target.value)} disabled={!hydrated} required />
              <button className="primary" type="submit" disabled={!hydrated}>View tickets</button>
            </div>
          </form>
        )) : (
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
        )}
      </main>
    </>
  );
}
