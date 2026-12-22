"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";

type Attachment = { id: string; uploader_name: string; file_name: string; content_type: string; size_bytes: number; created_at: string };
type Page = { items: Attachment[]; has_next: boolean };

async function errorMessage(response: Response, fallback: string) {
  const data = await response.json().catch(() => null);
  return typeof data?.detail === "string" ? data.detail : fallback;
}

export default function TicketAttachments({ id, token, canUpload, busy }: {
  id: string; token: string; canUpload: boolean; busy: boolean;
}) {
  const endpoint = `/api/local/tickets/${encodeURIComponent(id)}/attachments`;
  const [result, setResult] = useState<Page | null>(null);
  const [page, setPage] = useState(1);
  const [refresh, setRefresh] = useState(0);
  const [file, setFile] = useState<File | null>(null);
  const [loadingError, setLoadingError] = useState("");
  const [message, setMessage] = useState("");
  const [working, setWorking] = useState(false);
  const [denied, setDenied] = useState(false);
  const [closed, setClosed] = useState(false);
  const operation = useRef<AbortController | null>(null);
  const retry = useRef<string | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const maxBytes = 5 * 1024 * 1024;

  useEffect(() => {
    const controller = new AbortController();
    async function load() {
      try {
        const response = await fetch(`${endpoint}?page=${page}`, {
          headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: controller.signal,
        });
        if (!response.ok) {
          const error = await errorMessage(response, "Couldn’t load attachments.");
          if (!controller.signal.aborted) {
            setResult(null); setLoadingError(error); setDenied([401, 403, 404].includes(response.status));
          }
          return;
        }
        const data: Page = await response.json();
        if (!controller.signal.aborted) { setResult(data); setLoadingError(""); setDenied(false); }
      } catch {
        if (!controller.signal.aborted) { setResult(null); setLoadingError("Couldn’t load attachments."); }
      }
    }
    void load();
    return () => controller.abort();
  }, [endpoint, token, page, refresh]);

  useEffect(() => () => operation.current?.abort(), []);
  useEffect(() => { if (canUpload) setClosed(false); }, [canUpload]);

  function refreshList() {
    setResult(null); setLoadingError(""); setPage(1); setRefresh(value => value + 1);
  }

  async function upload(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file || operation.current || !canUpload || closed || denied || busy) return;
    if (!/\.(png|jpe?g|pdf)$/i.test(file.name) || !file.size || file.size > maxBytes || file.name.length > 180) {
      setMessage("Choose a nonempty PNG, JPEG or PDF (up to 5 MiB, file name up to 180 characters).");
      return;
    }
    const controller = new AbortController();
    operation.current = controller;
    retry.current ??= crypto.randomUUID();
    setWorking(true); setMessage("");
    try {
      const query = new URLSearchParams({ file_name: file.name, request_id: retry.current });
      const response = await fetch(`${endpoint}?${query}`, {
        method: "POST", headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/octet-stream" },
        body: file, signal: controller.signal,
      });
      if (!response.ok) {
        const error = await errorMessage(response, "Couldn’t upload the file.");
        if (!controller.signal.aborted) {
          if ([401, 403, 404].includes(response.status)) { setDenied(true); setResult(null); }
          if (response.status === 409 && error.startsWith("Closed tickets")) setClosed(true);
          setMessage(error);
        }
        return;
      }
      if (!controller.signal.aborted) {
        setFile(null); retry.current = null;
        if (input.current) input.current.value = "";
        setMessage("Attachment uploaded."); refreshList();
      }
    } catch {
      if (!controller.signal.aborted) setMessage("Couldn’t confirm the upload. Retry with the same file.");
    } finally {
      operation.current = null;
      if (!controller.signal.aborted) setWorking(false);
    }
  }

  async function download(item: Attachment) {
    if (operation.current || denied) return;
    const controller = new AbortController();
    operation.current = controller;
    setWorking(true); setMessage("");
    try {
      const response = await fetch(`${endpoint}/${item.id}/download`, {
        headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: controller.signal,
      });
      if (!response.ok) {
        const error = await errorMessage(response, "Couldn’t download the file.");
        if (!controller.signal.aborted) {
          if ([401, 403, 404].includes(response.status)) { setResult(null); setDenied(true); }
          setMessage(error);
        }
        return;
      }
      const blob = await response.blob();
      if (controller.signal.aborted) return;
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url; anchor.download = item.file_name;
      document.body.append(anchor); anchor.click(); anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch {
      if (!controller.signal.aborted) setMessage("Couldn’t download the file.");
    } finally {
      operation.current = null;
      if (!controller.signal.aborted) setWorking(false);
    }
  }

  return <section className="ticket-comments" aria-labelledby="ticket-attachments-heading">
    <div className="heading">
      <h3 id="ticket-attachments-heading">Attachments</h3>
      <button type="button" disabled={working} onClick={refreshList}>Refresh attachments</button>
    </div>
    {loadingError ? <p role="alert">{loadingError}</p> : !result ? <p role="status">Loading attachments…</p> :
      result.items.length ? <ul className="public-reply-list">
        {result.items.map(item => <li key={item.id} className="attachment-item">
          <div><strong className="attachment-name">{item.file_name}</strong>
            <p>{(item.size_bytes / 1024).toFixed(1)} KB · {item.uploader_name} · {new Date(item.created_at).toLocaleString()}</p></div>
          <button type="button" disabled={working || denied} onClick={() => void download(item)}>Download</button>
        </li>)}
      </ul> : <p>No attachments yet.</p>}
    {result && (page > 1 || result.has_next) && <div className="form-row">
      <button type="button" disabled={working || page === 1} onClick={() => { setResult(null); setPage(page - 1); }}>Newer</button>
      <button type="button" disabled={working || !result.has_next} onClick={() => { setResult(null); setPage(page + 1); }}>Older</button>
    </div>}
    {message && <p role="status">{message}</p>}
    {canUpload && !closed && !denied ? <form className="reply-composer" onSubmit={upload}>
      <label htmlFor="ticket-evidence">Upload evidence</label>
      <p id="attachment-help">PNG, JPEG or PDF, up to 5 MiB. Visible to the requester and authorized staff. Use fictional test files only.</p>
      <input ref={input} id="ticket-evidence" type="file" accept=".png,.jpg,.jpeg,.pdf" aria-describedby="attachment-help"
        disabled={working || busy} onChange={event => { setFile(event.target.files?.[0] ?? null); retry.current = null; setMessage(""); }} />
      <div className="form-row"><button className="primary" type="submit" disabled={!file || !result || working || busy}>Upload attachment</button></div>
    </form> : !denied && <p>Closed tickets are read-only. Existing attachments remain downloadable.</p>}
  </section>;
}
