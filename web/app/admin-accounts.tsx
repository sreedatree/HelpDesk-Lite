"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { scrollTableWithKeyboard } from "./table-keyboard";

type Role = "requester" | "agent" | "admin";
type Account = { id: string; name: string; role: Role; is_active: boolean; version: number };
type AccountPage = { items: Account[]; has_next: boolean };
type AuditEvent = { id: string; actor_name: string; target_name: string; occurred_at: string;
  changed_fields: Record<string, { from: string | boolean; to: string | boolean }> };
type AuditPage = { items: AuditEvent[]; has_next: boolean };
const roleNames: Record<Role, string> = { requester: "Requester", agent: "Agent", admin: "Administrator" };
const url = "/api/local/admin/accounts";

async function message(response: Response) {
  const data = await response.json().catch(() => null);
  return typeof data?.detail === "string" ? data.detail : "Could not complete this request.";
}

function showValue(value: string | boolean) {
  return typeof value === "boolean" ? (value ? "Active" : "Inactive") : roleNames[value as Role] ?? value;
}

export default function AdminAccounts({ token, viewerId, onExit, onSelfChanged }: {
  token: string; viewerId: string; onExit: () => void; onSelfChanged: () => void;
}) {
  const [draft, setDraft] = useState("");
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [data, setData] = useState<AccountPage | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [refresh, setRefresh] = useState(0);
  const [selected, setSelected] = useState<Account | null>(null);
  const [role, setRole] = useState<Role>("requester");
  const [active, setActive] = useState(true);
  const [confirm, setConfirm] = useState(false);
  const [saving, setSaving] = useState(false);
  const [auditPage, setAuditPage] = useState(1);
  const [audit, setAudit] = useState<AuditPage | null>(null);
  const [auditError, setAuditError] = useState("");
  const pending = useRef<AbortController | null>(null);
  const locked = useRef(false);
  const selectedId = selected?.id;
  const changed = selected !== null && (selected.role !== role || selected.is_active !== active);
  const headers = { Authorization: `Bearer ${token}` };

  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => {
    const abort = new AbortController();
    setData(null); setError("");
    async function load() {
      try {
        const response = await fetch(`${url}?${new URLSearchParams({ page: String(page), q: query })}`, {
          headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: abort.signal,
        });
        if (!response.ok) throw new Error(await message(response));
        const result: AccountPage = await response.json();
        if (!abort.signal.aborted) setData(result);
      } catch (failure) {
        if (!abort.signal.aborted) { setError(failure instanceof Error ? failure.message : "Could not load accounts."); setSelected(null); }
      }
    }
    void load();
    return () => abort.abort();
  }, [token, page, query, refresh]);

  useEffect(() => {
    if (!selectedId) return;
    const abort = new AbortController();
    setAudit(null); setAuditError("");
    async function load() {
      try {
        const response = await fetch(`${url}/${selectedId}/audit?page=${auditPage}`, {
          headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: abort.signal,
        });
        if (!response.ok) throw new Error(await message(response));
        const result: AuditPage = await response.json();
        if (!abort.signal.aborted) setAudit(result);
      } catch (failure) {
        if (!abort.signal.aborted) setAuditError(failure instanceof Error ? failure.message : "Could not load history.");
      }
    }
    void load();
    return () => abort.abort();
  }, [token, selectedId, auditPage, refresh]);

  function choose(account: Account) {
    setSelected(account); setRole(account.role); setActive(account.is_active); setConfirm(false);
    setNotice(""); setError("");
    if (selectedId !== account.id || auditPage !== 1) { setAudit(null); setAuditPage(1); }
  }

  function reload() { setSelected(null); setConfirm(false); setRefresh(n => n + 1); }

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selected || !changed || locked.current) return;
    if (!confirm) { setConfirm(true); return; }
    locked.current = true;
    setSaving(true); setError(""); setNotice("");
    const abort = new AbortController(); pending.current = abort;
    try {
      const response = await fetch(`${url}/${selected.id}`, {
        method: "PATCH", headers: { ...headers, "Content-Type": "application/json" },
        body: JSON.stringify({ version: selected.version, role, is_active: active }), signal: abort.signal,
      });
      if (!response.ok) {
        const detail = await message(response);
        if (!abort.signal.aborted) { reload(); setNotice(detail); }
        return;
      }
      const saved: Account = await response.json();
      if (abort.signal.aborted) return;
      if (saved.id === viewerId && (saved.role !== "admin" || !saved.is_active)) { onSelfChanged(); return; }
      setSelected(saved); setRole(saved.role); setActive(saved.is_active); setConfirm(false);
      setNotice(`Access saved for ${saved.name}.`); setRefresh(n => n + 1);
    } catch {
      if (!abort.signal.aborted) { reload(); setNotice("Could not confirm the change. Review the refreshed account before retrying."); }
    } finally {
      pending.current = null; locked.current = false;
      if (!abort.signal.aborted) setSaving(false);
    }
  }

  return <>
    <div className="heading"><div><h1>Manage accounts</h1><p>Review and change access for registered accounts.</p></div>
      <button type="button" disabled={saving} onClick={onExit}>Back to ticket queue</button></div>
    <section className="panel" aria-label="Account directory">
      <form className="toolbar" onSubmit={event => { event.preventDefault(); setQuery(draft.trim()); setPage(1); reload(); }}>
        <div className="form-row"><label htmlFor="account-search">Find by name</label>
          <input id="account-search" value={draft} maxLength={120} onChange={event => setDraft(event.target.value)} disabled={saving}/>
          <button type="submit" disabled={saving}>Search</button>
          <button type="button" disabled={saving} onClick={() => { setDraft(""); setQuery(""); setPage(1); reload(); }}>Clear</button></div>
        <button type="button" disabled={saving} onClick={reload}>Refresh accounts</button>
      </form>
      {notice && <p className="notice" role="status">{notice}</p>}
      {error ? <p className="notice" role="alert">{error}</p> : !data ? <p className="notice" role="status">Loading accounts…</p> : <>
        <div className="table-scroll" role="region" aria-label="Accounts table" tabIndex={0} onKeyDown={scrollTableWithKeyboard}><table className="ticket-table"><thead><tr><th scope="col">Name</th><th scope="col">Role</th><th scope="col">Account status</th><th scope="col">Actions</th></tr></thead>
          <tbody>{data.items.map(account => <tr key={account.id}><th scope="row">{account.name}{account.id === viewerId && <span className="account-you"> (you)</span>}</th>
            <td>{roleNames[account.role]}</td><td><span className="status" data-status={account.is_active ? "open" : "closed"}>{account.is_active ? "Active" : "Inactive"}</span></td>
            <td><button type="button" className="ticket-link" disabled={saving} aria-expanded={selectedId === account.id} onClick={() => choose(account)}>Manage <span className="sr-only">{account.name}</span></button></td></tr>)}</tbody></table></div>
        {!data.items.length && <p className="notice">No matching accounts.</p>}
        <div className="paging"><span>Page {page}</span><div><button type="button" disabled={saving || page === 1} onClick={() => { setPage(n => n - 1); reload(); }}>Previous</button>
          <button type="button" disabled={saving || !data.has_next} onClick={() => { setPage(n => n + 1); reload(); }}>Next</button></div></div>
      </>}
    </section>
    {selected && <section className="panel ticket-details account-details" aria-labelledby="account-heading">
      <div className="heading"><div><h2 id="account-heading">{selected.name}</h2><p>{roleNames[selected.role]} · {selected.is_active ? "Active" : "Inactive"}</p></div>
        <button type="button" disabled={saving} onClick={() => { setSelected(null); setConfirm(false); }}>Close</button></div>
      <form className="ticket-form account-edit" onSubmit={save}>
        <div className="ticket-fields"><label>Role<select value={role} disabled={saving} onChange={event => { setRole(event.target.value as Role); setConfirm(false); }}>
          {Object.entries(roleNames).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
          <label>Account status<select value={active ? "active" : "inactive"} disabled={saving} onChange={event => { setActive(event.target.value === "active"); setConfirm(false); }}>
            <option value="active">Active</option><option value="inactive">Inactive</option></select></label></div>
        {changed && <p>Tickets and team memberships are retained. Reassign unfinished work if the agent loses access.</p>}
        {confirm && <div className="account-confirm" role="status"><strong>Confirm access change for {selected.name}</strong>
          <p>{roleNames[selected.role]} → {roleNames[role]}; {selected.is_active ? "Active" : "Inactive"} → {active ? "Active" : "Inactive"}.</p>
          {selected.id === viewerId && <p>This changes your own access and may sign you out.</p>}</div>}
        <div className="form-row"><button type="submit" className="primary" disabled={saving || !changed}>{saving ? "Saving…" : confirm ? "Confirm change" : "Review change"}</button>
          {confirm && <button type="button" disabled={saving} onClick={() => setConfirm(false)}>Cancel</button>}</div>
      </form>
      <div className="account-history"><h3>Account audit history</h3>
        {auditError ? <p role="alert">{auditError}</p> : !audit ? <p role="status">Loading history…</p> : <>
          {!audit.items.length ? <p>No access changes recorded.</p> : <ul className="resolution-history">{audit.items.map(event => <li key={event.id}>
            <strong>{event.actor_name}</strong> · <time dateTime={event.occurred_at}>{new Date(event.occurred_at).toLocaleString()}</time>
            <ul>{Object.entries(event.changed_fields).map(([field, value]) => <li key={field}>{field === "is_active" ? "Account status" : "Role"}: {showValue(value.from)} → {showValue(value.to)}</li>)}</ul></li>)}</ul>}
          <div className="paging"><span>Page {auditPage}</span><div><button type="button" disabled={auditPage === 1 || saving} onClick={() => setAuditPage(n => n - 1)}>Previous</button>
            <button type="button" disabled={!audit.has_next || saving} onClick={() => setAuditPage(n => n + 1)}>Next</button></div></div>
        </>}
      </div>
    </section>}
  </>;
}
