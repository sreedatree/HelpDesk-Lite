"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { scrollTableWithKeyboard } from "./table-keyboard";

type Team = { id: string; name: string; is_active: boolean; version: number };
type Agent = { id: string; name: string };
type Member = Agent & { role: string; is_active: boolean };
type Audit = { id: string; actor_name: string; action: string; occurred_at: string; details: {
  name?: string; from?: { name: string; is_active: boolean } | null; to?: { name: string; is_active: boolean };
} };
type Page<T> = { items: T[]; has_next: boolean };
type Pending = { path: string; method: "POST" | "PATCH"; body: object; label: string };
const url = "/api/local/admin/teams";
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
  const { from, to, name } = event.details;
  if (event.action === "member_added") return `Added ${name} to team`;
  if (event.action === "member_removed") return `Removed ${name} from team`;
  if (event.action === "created") return `Created ${to?.name}`;
  return [from?.name !== to?.name ? `Name: ${from?.name} → ${to?.name}` : "",
    from?.is_active !== to?.is_active ? `Status: ${status(!!from?.is_active)} → ${status(!!to?.is_active)}` : ""].filter(Boolean).join("; ");
}

export default function AdminTeams({ token, onExit }: { token: string; onExit: () => void }) {
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [memberPage, setMemberPage] = useState(1);
  const [auditPage, setAuditPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [selected, setSelected] = useState<Team | null>(null);
  const [creating, setCreating] = useState(false);
  const [name, setName] = useState("");
  const [active, setActive] = useState(true);
  const [agent, setAgent] = useState("");
  const [pending, setPending] = useState<Pending | null>(null);
  const [saving, setSaving] = useState(false);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const controller = useRef<AbortController | null>(null);
  const confirmButton = useRef<HTMLButtonElement | null>(null);
  useEffect(() => { if (pending) confirmButton.current?.focus(); }, [pending]);
  useEffect(() => () => controller.current?.abort(), []);
  const directory = useLoad<Page<Team>>(`${url}?${new URLSearchParams({ page: String(page), q: search })}`, token, refresh);
  const roster = useLoad<Page<Member>>(selected ? `${url}/${selected.id}/members?page=${memberPage}` : null, token, refresh);
  const audit = useLoad<Page<Audit>>(selected ? `${url}/${selected.id}/audit?page=${auditPage}` : null, token, refresh);
  const agents = useLoad<Agent[]>(selected?.is_active ? "/api/local/tickets/assignment-agents" : null, token, refresh);
  const locked = saving || pending !== null;
  const changed = creating ? !!name.trim() : !!selected && (name.trim() !== selected.name || active !== selected.is_active);

  function choose(team: Team | null, create = false) {
    setSelected(team); setCreating(create); setName(team?.name ?? ""); setActive(team?.is_active ?? true);
    setAgent(""); setMemberPage(1); setAuditPage(1); setPending(null); setError(""); setNotice("");
  }
  function reload() { choose(null); setRefresh(n => n + 1); }
  function review(event: FormEvent) {
    event.preventDefault();
    if (!changed || locked) return;
    if (creating) setPending({ path: url, method: "POST", body: { name: name.trim() }, label: `Create team ${name.trim()}?` });
    else if (selected) setPending({ path: `${url}/${selected.id}`, method: "PATCH",
      body: { name: name.trim(), is_active: active, version: selected.version },
      label: `Save ${selected.name} as ${name.trim()} (${status(active)})?` });
  }
  function membership(user: Agent, add: boolean) {
    if (!selected || locked) return;
    setPending({ path: `${url}/${selected.id}/members/${user.id}`, method: "PATCH",
      body: { version: selected.version, is_member: add },
      label: `${add ? "Add" : "Remove"} ${user.name} ${add ? "to" : "from"} ${selected.name}?` });
  }
  async function save() {
    if (!pending || controller.current) return;
    const abort = new AbortController(); controller.current = abort;
    setSaving(true); setError(""); setNotice("");
    try {
      const team = await read<Team>(pending.path, token, abort.signal, pending);
      if (abort.signal.aborted) return;
      choose(team); setNotice(`Saved ${team.name}.`); setRefresh(n => n + 1);
    } catch (failure) {
      if (!abort.signal.aborted) { choose(null); setError(failure instanceof Error ? failure.message : "Could not confirm change."); setRefresh(n => n + 1); }
    } finally {
      controller.current = null;
      if (!abort.signal.aborted) setSaving(false);
    }
  }

  return <>
    <div className="heading"><div><h1>Manage teams</h1><p>Create teams, manage support agents and review membership history.</p></div>
      <button type="button" disabled={locked} onClick={onExit}>Back to ticket queue</button></div>
    {notice && <p className="notice" role="status">{notice}</p>}
    {error && <p className="notice" role="alert">{error}</p>}
    <section className="panel" aria-label="Team directory">
      <form className="toolbar" onSubmit={event => { event.preventDefault(); setSearch(draft.trim()); setPage(1); reload(); }}>
        <div className="form-row"><label htmlFor="team-search">Find team</label><input id="team-search" value={draft} maxLength={120} disabled={locked} onChange={e => setDraft(e.target.value)}/>
          <button disabled={locked}>Search</button><button type="button" disabled={locked} onClick={() => { setDraft(""); setSearch(""); setPage(1); reload(); }}>Clear</button></div>
        <div className="form-row"><button type="button" disabled={locked} onClick={reload}>Refresh teams</button><button type="button" className="primary" disabled={locked} onClick={() => choose(null, true)}>New team</button></div>
      </form>
      {directory?.error ? <p role="alert">{directory.error}</p> : !directory?.data ? <p role="status">Loading teams…</p> : <>
        <div className="table-scroll" role="region" aria-label="Teams table" tabIndex={0} onKeyDown={scrollTableWithKeyboard}><table className="ticket-table"><thead><tr><th scope="col">Team</th><th scope="col">Status</th><th scope="col">Actions</th></tr></thead>
          <tbody>{directory.data.items.map(team => <tr key={team.id}><th scope="row">{team.name}</th><td>{status(team.is_active)}</td>
            <td><button className="ticket-link" type="button" disabled={locked} aria-expanded={selected?.id === team.id} onClick={() => choose(team)}>Manage <span className="sr-only">{team.name}</span></button></td></tr>)}</tbody></table></div>
        {!directory.data.items.length && <p>No matching teams.</p>}
        <Paging page={page} next={directory.data.has_next} disabled={locked} onPage={p => { setPage(p); reload(); }}/>
      </>}
    </section>
    {(creating || selected) && <section className="panel ticket-details account-details" aria-label="Team details">
      <div className="heading"><h2>{creating ? "New team" : selected?.name}</h2><button type="button" disabled={locked} onClick={() => choose(null)}>Close</button></div>
      {pending && <div className="account-confirm" role="status"><strong>{pending.label}</strong><p>Existing ticket assignments are unchanged.</p>
        <div className="form-row"><button ref={confirmButton} className="primary" type="button" disabled={saving} onClick={save}>{saving ? "Saving…" : "Confirm change"}</button>
          <button type="button" disabled={saving} onClick={() => setPending(null)}>Cancel</button></div></div>}
      <form className="ticket-form account-edit" onSubmit={review}>
        <div className="ticket-fields"><label>Team name<input required maxLength={120} value={name} disabled={locked} onChange={e => setName(e.target.value)}/></label>
          {!creating && <label>Team status<select value={String(active)} disabled={locked} onChange={e => setActive(e.target.value === "true")}><option value="true">Active</option><option value="false">Inactive</option></select></label>}</div>
        {!active && <p>Active categories must be rerouted before deactivation. Existing tickets and memberships remain intact.</p>}
        <button type="submit" className="primary" disabled={!changed || locked}>Review {creating ? "new team" : "changes"}</button>
      </form>
      {selected && <>
        <h3>Team members</h3><p>Removing a member ends access through this team, but does not remove their direct ticket assignments.</p>
        {roster?.error ? <p role="alert">{roster.error}</p> : !roster?.data ? <p role="status">Loading members…</p> : <>
          <div className="table-scroll" role="region" aria-label="Team members table" tabIndex={0} onKeyDown={scrollTableWithKeyboard}><table className="ticket-table"><thead><tr><th scope="col">Name</th><th scope="col">Membership access</th><th scope="col">Actions</th></tr></thead><tbody>
            {roster.data.items.map(member => <tr key={member.id}><th scope="row">{member.name}</th><td>{member.role === "agent" && member.is_active ? "Active agent" : "Dormant"}</td>
              <td><button type="button" disabled={locked} onClick={() => membership(member, false)}>Remove <span className="sr-only">{member.name}</span></button></td></tr>)}
          </tbody></table></div>{!roster.data.items.length && <p>No members yet.</p>}
          <Paging page={memberPage} next={roster.data.has_next} disabled={locked} onPage={setMemberPage}/>
        </>}
        {selected.is_active && <div className="form-row">
          {agents?.error ? <p role="alert">{agents.error}</p> : <><label htmlFor="team-agent">Add an active agent</label>
            <select id="team-agent" value={agent} disabled={locked || !agents?.data} onChange={e => setAgent(e.target.value)}>
              <option value="">Select agent</option>{agents?.data?.filter(a => !roster?.data?.items.some(m => m.id === a.id)).map(a => <option value={a.id} key={a.id}>{a.name}</option>)}</select>
            <button type="button" disabled={locked || !agent} onClick={() => { const choice = agents?.data?.find(a => a.id === agent); if (choice) membership(choice, true); }}>Review addition</button></>}
        </div>}
        <div className="account-history"><h3>Team audit history</h3>
          {audit?.error ? <p role="alert">{audit.error}</p> : !audit?.data ? <p role="status">Loading history…</p> : <>
            {!audit.data.items.length ? <p>No changes recorded.</p> : <ul className="resolution-history">{audit.data.items.map(event => <li key={event.id}><strong>{event.actor_name}</strong> · <time dateTime={event.occurred_at}>{new Date(event.occurred_at).toLocaleString()}</time><p>{auditText(event)}</p></li>)}</ul>}
            <Paging page={auditPage} next={audit.data.has_next} disabled={locked} onPage={setAuditPage}/>
          </>}
        </div>
      </>}

    </section>}
  </>;
}
