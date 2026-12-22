"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

type Reply = {
  id: string;
  author_name: string;
  author_role: "requester" | "agent" | "admin";
  body: string;
  created_at: string;
};
type ReplyPage = { items: Reply[]; has_next: boolean };
const roles = { requester: "Requester", agent: "Agent", admin: "Admin" };

export default function TicketComments({ id, token, canReply, busy, internal = false }: {
  id: string; token: string; canReply: boolean; busy: boolean; internal?: boolean;
}) {
  const [result, setResult] = useState<ReplyPage | null>(null);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [draft, setDraft] = useState("");
  const [loadError, setLoadError] = useState("");
  const [postMessage, setPostMessage] = useState("");
  const [posting, setPosting] = useState(false);
  const [closed, setClosed] = useState(false);
  const [unavailable, setUnavailable] = useState(false);
  const pending = useRef<AbortController | null>(null);
  const retry = useRef<{ body: string; request_id: string } | null>(null);
  const endpoint = `/api/local/tickets/${encodeURIComponent(id)}/${internal ? "internal-notes" : "comments"}`;
  const sectionId = internal ? "internal-notes" : "public-replies";
  const item = internal ? "note" : "reply";
  const items = internal ? "notes" : "replies";
  const heading = internal ? "Internal notes" : "Public replies";
  const bodyId = `${sectionId}-body`;
  const helpId = `${sectionId}-help`;

  useEffect(() => {
    const abort = new AbortController();
    async function load() {
      try {
        const response = await fetch(`${endpoint}?page=${page}`, {
          headers: { Authorization: `Bearer ${token}` }, signal: abort.signal, cache: "no-store",
        });
        if (abort.signal.aborted) return;
        if (!response.ok) {
          setResult(null);
          setUnavailable(response.status === 401 || response.status === 403 || response.status === 404);
          const data = await response.json().catch(() => null);
          if (!abort.signal.aborted) setLoadError(typeof data?.detail === "string" ? data.detail : `Couldn’t load ${items}. Try again.`);
          return;
        }
        const data: ReplyPage = await response.json();
        if (!abort.signal.aborted) {
          setResult(data);
          setLoadError("");
          setUnavailable(false);
        }
      } catch {
        if (!abort.signal.aborted) { setResult(null); setLoadError(`Couldn’t load ${items}. Try again.`); }
      }
    }
    void load();
    return () => abort.abort();
  }, [endpoint, token, page, refresh, items]);

  useEffect(() => () => pending.current?.abort(), []);
  useEffect(() => { if (canReply) setClosed(false); }, [canReply]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const body = draft.trim();
    if (!body || !canReply || closed || unavailable || busy || pending.current) return;
    // Reuse the same submission key if a response is lost. Editing the text
    // starts a new submission instead of reusing a key for different content.
    if (retry.current?.body !== body) retry.current = { body, request_id: crypto.randomUUID() };
    const abort = new AbortController();
    pending.current = abort;
    setPosting(true);
    setPostMessage("");
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify(retry.current),
        signal: abort.signal,
      });
      if (abort.signal.aborted) return;
      if (!response.ok) {
        const data = await response.json().catch(() => null);
        if (abort.signal.aborted) return;
        if (response.status === 409 && typeof data?.detail === "string" && data.detail.startsWith("Closed tickets")) setClosed(true);
        if ([401, 403, 404].includes(response.status)) { setUnavailable(true); setResult(null); }
        setPostMessage(typeof data?.detail === "string" ? data.detail : `Couldn’t confirm the ${item}. Your text is saved here; try again.`);
        return;
      }
      setDraft("");
      retry.current = null;
      setPostMessage(internal ? "Internal note added." : "Reply posted.");
      setResult(null);
      setPage(1);
      setRefresh(value => value + 1);
    } catch {
      if (!abort.signal.aborted) setPostMessage(`Couldn’t confirm the ${item}. Your text is saved here; try again.`);
    } finally {
      pending.current = null;
      if (!abort.signal.aborted) setPosting(false);
    }
  }

  return <section className={internal ? "ticket-comments internal-notes" : "ticket-comments"} aria-labelledby={sectionId}>
    <div className="heading">
      <h3 id={sectionId}>{heading}</h3>
      <button type="button" disabled={posting} onClick={() => {
        setResult(null); setLoadError(""); setPage(1); setRefresh(value => value + 1);
      }}>Refresh {items}</button>
    </div>
    {internal && <p className="internal-note-warning">Staff only. Requesters cannot see notes in this section.</p>}
    {loadError ? <p role="alert">{loadError}</p> : !result ? <p role="status">Loading {items}…</p> :
      result.items.length ? <ol className="public-reply-list">
        {result.items.map(reply => <li key={reply.id}>
          <div className="reply-heading">
            <strong>{reply.author_name}</strong>
            <span className="status">{roles[reply.author_role]}</span>
            <time dateTime={reply.created_at}>{new Date(reply.created_at).toLocaleString()}</time>
          </div>
          <p className="ticket-description">{reply.body}</p>
        </li>)}
      </ol> : <p>No {items} yet.</p>}
    {result && (page > 1 || result.has_next) && <div className="form-row">
      <button type="button" disabled={page === 1 || posting} onClick={() => { setResult(null); setPage(page - 1); }}>Newer {items}</button>
      <button type="button" disabled={!result.has_next || posting} onClick={() => { setResult(null); setPage(page + 1); }}>Older {items}</button>
    </div>}
    {postMessage && <p role="status">{postMessage}</p>}
    {canReply && !closed && !unavailable ? <form className="reply-composer" onSubmit={submit}>
      <label htmlFor={bodyId}>{internal ? "Write an internal note" : "Write a public reply"}</label>
      <p id={helpId}>{internal ? "Visible only to authorized agents and admins." : "Visible to the requester and authorized support staff."}</p>
      <textarea id={bodyId} aria-describedby={helpId} rows={4} maxLength={5000}
        value={draft} required disabled={posting || busy} onChange={event => setDraft(event.target.value)} />
      <div className="form-row">
        <button className="primary" type="submit" disabled={posting || busy || !result || !draft.trim()}>
          {posting ? "Posting…" : internal ? "Add internal note" : "Post reply"}
        </button>
        <span className="reply-count">{draft.length}/5000</span>
      </div>
    </form> : !unavailable && <p>Closed tickets are read-only. Previous {items} remain visible.</p>}
  </section>;
}
