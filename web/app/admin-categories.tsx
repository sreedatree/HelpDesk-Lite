"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { scrollTableWithKeyboard } from "./table-keyboard";

type Category = { id: string; name: string; team_id: string; team_name: string; team_active: boolean; is_active: boolean; version: number };
type RoutingTeam = { id: string; name: string };
type Snapshot = { name: string; team_id: string; team_name: string; is_active: boolean };
type Audit = { id: string; actor_name: string; action: string; occurred_at: string; details: { from?: Snapshot | null; to?: Snapshot } };
type Page<T> = { items: T[]; has_next: boolean };
type Pending = { path: string; method: "POST" | "PATCH"; body: object; label: string };
const url = "/api/local/admin/categories";
const status = (active: boolean) => active ? "Active" : "Inactive";

async function read<T>(path: string, token: string, signal: AbortSignal, change?: Pending): Promise<T> {
  const response = await fetch(path, {
    method: change?.method ?? "GET", cache: "no-store", signal,
    headers: { Authorization: `Bearer ${token}`, ...(change ? { "Content-Type": "application/json" } : {}) },
    body: change ? JSON.stringify(change.body) : undefined,
  });
  if (!response.ok) {
    const data = await response.json().catch(() => null);
    throw new Error(typeof data?.detail === "string" ? data.detail : "Could not complete this request.");
  }
  return response.json();
}

function useLoad<T>(path: string | null, token: string, refresh: number) {
  const [result, setResult] = useState<{ key: string; data?: T; error?: string } | null>(null);
  const key = `${path}:${refresh}`;
  useEffect(() => {
    if (!path) return;
    const abort = new AbortController();
    read<T>(path, token, abort.signal).then(data => {
      if (!abort.signal.aborted) setResult({ key, data });
    }).catch(error => {
      if (!abort.signal.aborted) setResult({ key, error: error.message });
    });
    return () => abort.abort();
  }, [key, path, token]);
  return result?.key === key ? result : null;
}

function Paging({ page, next, onPage, disabled }: { page: number; next: boolean; onPage: (page: number) => void; disabled: boolean }) {
  return <div className="paging"><span>Page {page}</span><div>
    <button type="button" disabled={disabled || page === 1} onClick={() => onPage(page - 1)}>Previous</button>
    <button type="button" disabled={disabled || !next} onClick={() => onPage(page + 1)}>Next</button>
  </div></div>;
}

function auditText(event: Audit) {
  const { from, to } = event.details;
  if (event.action === "created") return `Created ${to?.name} → ${to?.team_name}`;
  return [from?.name !== to?.name ? `Name: ${from?.name} → ${to?.name}` : "",
    from?.team_id !== to?.team_id ? `Routing: ${from?.team_name} → ${to?.team_name}` : "",
    from?.is_active !== to?.is_active ? `Status: ${status(!!from?.is_active)} → ${status(!!to?.is_active)}` : ""].filter(Boolean).join("; ");
}

export default function AdminCategories({ token, onExit }: { token: string; onExit: () => void }) {
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [auditPage, setAuditPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [selected, setSelected] = useState<Category | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [teamId, setTeamId] = useState("");
  const [active, setActive] = useState(true);
  const [pending, setPending] = useState<Pending | null>(null);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);
  const confirmButton = useRef<HTMLButtonElement | null>(null);
  useEffect(() => { if (pending) confirmButton.current?.focus(); }, [pending]);
  useEffect(() => () => controller.current?.abort(), []);
  const directory = useLoad<Page<Category>>(`${url}?${new URLSearchParams({ page: String(page), q: search })}`, token, refresh);
  const routing = useLoad<RoutingTeam[]>(creating || selected ? `${url}/routing-teams` : null, token, refresh);
  const audit = useLoad<Page<Audit>>(selected ? `${url}/${selected.id}/audit?page=${auditPage}` : null, token, refresh);
  const locked = saving || pending !== null;
  const activeTeam = routing?.data?.find(team => team.id === teamId);
  const permittedTeam = !!activeTeam || (!!selected && !active && selected.team_id === teamId && !!routing?.data);
  const changed = creating ? !!name.trim() && !!teamId :
    !!selected && (name.trim() !== selected.name || active !== selected.is_active || teamId !== selected.team_id);

  function choose(category: Category | null, create = false) {
    setSelected(category); setCreating(create); setName(category?.name ?? ""); setActive(category?.is_active ?? true);
    setTeamId(category?.team_id ?? ""); setAuditPage(1); setPending(null); setError(""); setNotice("");
  }
  function reload() { choose(null); setRefresh(n => n + 1); }
  function review(event: FormEvent) {
    event.preventDefault();
    if (!changed || locked || !name.trim() || !permittedTeam) return;
    const teamName = activeTeam?.name ?? selected?.team_name;
    if (creating) setPending({ path: url, method: "POST", body: { name: name.trim(), team_id: teamId },
      label: `Create ${name.trim()} routed to ${teamName}?` });
    else if (selected) setPending({ path: `${url}/${selected.id}`, method: "PATCH",
      body: { name: name.trim(), team_id: teamId, is_active: active, version: selected.version },
      label: `Save ${name.trim()} routed to ${teamName} (${status(active)})?` });
  }
  async function save() {
    if (!pending || controller.current) return;
    const abort = new AbortController(); controller.current = abort;
    setSaving(true); setError(""); setNotice("");
    try {
      const category = await read<Category>(pending.path, token, abort.signal, pending);
      if (abort.signal.aborted) return;
      choose(category); setNotice(`Saved ${category.name}.`); setRefresh(n => n + 1);
    } catch (failure) {
      if (!abort.signal.aborted) {
        setPending(null); setError(failure instanceof Error ? failure.message : "Could not confirm change.");
        setRefresh(n => n + 1);
      }
    } finally {
      controller.current = null;
      if (!abort.signal.aborted) setSaving(false);
    }
  }
  return <>
    <div className="heading"><div><h1>Manage categories</h1><p>Configure issue types and routing for new tickets.</p></div>
      <button type="button" disabled={locked} onClick={onExit}>Back to ticket queue</button></div>
    {notice && <p className="notice" role="status">{notice}</p>}
    {error && <p className="notice" role="alert">{error}</p>}
    <section className="panel" aria-label="Category directory">
      <form className="toolbar" onSubmit={event => { event.preventDefault(); setSearch(draft.trim()); setPage(1); reload(); }}>
        <div className="form-row"><label htmlFor="category-search">Find category</label>
          <input id="category-search" value={draft} maxLength={120} disabled={locked} onChange={e => setDraft(e.target.value)}/>
          <button disabled={locked}>Search</button><button type="button" disabled={locked} onClick={() => { setDraft(""); setSearch(""); setPage(1); reload(); }}>Clear</button></div>
        <div className="form-row"><button type="button" disabled={locked} onClick={reload}>Refresh categories</button><button type="button" className="primary" disabled={locked} onClick={() => choose(null, true)}>New category</button></div>
      </form>
      {directory?.error ? <p role="alert">{directory.error}</p> : !directory?.data ? <p role="status">Loading categories…</p> : <>
        <div className="table-scroll" role="region" aria-label="Categories table" tabIndex={0} onKeyDown={scrollTableWithKeyboard}><table className="ticket-table"><thead><tr><th scope="col">Category</th><th scope="col">Routing team</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
          <tbody>{directory.data.items.map(category => <tr key={category.id}><th scope="row">{category.name}</th><td>{category.team_name}{!category.team_active && " (inactive)"}</td><td>{status(category.is_active)}</td>
            <td><button className="ticket-link" type="button" disabled={locked} aria-expanded={selected?.id === category.id} onClick={() => choose(category)}>Manage <span className="sr-only">{category.name}</span></button></td></tr>)}</tbody></table></div>
        {!directory.data.items.length && <p>No matching categories.</p>}
        <Paging page={page} next={directory.data.has_next} disabled={locked} onPage={p => { setPage(p); reload(); }}/>
      </>}
    </section>
    {(creating || selected) && <section className="panel ticket-details account-details" aria-label="Category details">
      <div className="heading"><h2>{creating ? "New category" : selected?.name}</h2><button type="button" disabled={locked} onClick={() => choose(null)}>Close</button></div>
      {pending && <div className="account-confirm" role="status"><strong>{pending.label}</strong><p>Only future submissions use the new routing. Existing tickets retain their teams and assignments.</p>
        <div className="form-row"><button ref={confirmButton} className="primary" type="button" disabled={saving} onClick={save}>{saving ? "Saving…" : "Confirm change"}</button>
          <button type="button" disabled={saving} onClick={() => setPending(null)}>Cancel</button></div></div>}
      <form className="ticket-form account-edit" onSubmit={review}>
        <div className="ticket-fields"><label>Category name<input required maxLength={120} value={name} disabled={locked} onChange={e => setName(e.target.value)}/></label>
          <label>Routing team<select required value={teamId} disabled={locked || !routing?.data} onChange={e => setTeamId(e.target.value)}>
            <option value="">Select active team</option>
            {selected && !routing?.data?.some(t => t.id === selected.team_id) && <option value={selected.team_id}>{selected.team_name} (current)</option>}
            {routing?.data?.map(t => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select></label>
          {!creating && <label>Category status<select value={String(active)} disabled={locked} onChange={e => setActive(e.target.value === "true")}><option value="true">Active</option><option value="false">Inactive</option></select></label>}
        </div>
        {routing?.error && <p role="alert">{routing.error}</p>}
        {routing?.data && teamId && !permittedTeam && <p>Choose an active team to activate or reroute this category.</p>}
        {!active && <p>Inactive categories are unavailable for new submissions. Existing tickets remain accessible.</p>}
        <button type="submit" className="primary" disabled={!changed || !name.trim() || !permittedTeam || locked}>Review {creating ? "new category" : "changes"}</button>
      </form>
      {selected && <div className="account-history"><h3>Category audit history</h3>
        {audit?.error ? <p role="alert">{audit.error}</p> : !audit?.data ? <p role="status">Loading history…</p> : <>
          {!audit.data.items.length ? <p>No changes recorded.</p> : <ul className="resolution-history">{audit.data.items.map(event => <li key={event.id}><strong>{event.actor_name}</strong> · <time dateTime={event.occurred_at}>{new Date(event.occurred_at).toLocaleString()}</time><p>{auditText(event)}</p></li>)}</ul>}
          <Paging page={auditPage} next={audit.data.has_next} disabled={locked} onPage={setAuditPage}/>
        </>}
      </div>}
    </section>}
  </>;
}
