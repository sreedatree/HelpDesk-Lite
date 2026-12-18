"use client";

import { useEffect, useId, useRef, useState, type FormEvent } from "react";

type Category = { id: string; name: string };
export type SavedTicket = { id: string; title: string };

export default function NewTicketForm({
  token, original, onCancel, onSaved,
}: {
  token: string;
  original?: { id: string; title: string };
  onCancel: () => void;
  onSaved: (ticket: SavedTicket) => void;
}) {
  const [categories, setCategories] = useState<Category[]>([]);
  const [categoryStatus, setCategoryStatus] = useState<"loading" | "ready" | "failed">("loading");
  const [categoryAttempt, setCategoryAttempt] = useState(0);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const heading = useRef<HTMLHeadingElement>(null);
  const headingId = useId();
  const pending = useRef<AbortController | null>(null);
  const lastSubmission = useRef<{ payload: string; id: string } | null>(null);

  useEffect(() => {
    heading.current?.focus();
    return () => pending.current?.abort();
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    async function loadCategories() {
      try {
        const response = await fetch("/api/local/categories", {
          headers: { Authorization: `Bearer ${token}` },
          signal: controller.signal,
        });
        if (!response.ok) throw new Error("Could not load categories");
        const options: Category[] = await response.json();
        if (!controller.signal.aborted) {
          setCategories(options);
          setCategoryStatus("ready");
        }
      } catch {
        if (!controller.signal.aborted) setCategoryStatus("failed");
      }
    }
    void loadCategories();
    return () => controller.abort();
  }, [token, categoryAttempt]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (pending.current) return;
    const form = new FormData(event.currentTarget);
    const payload = {
      title: String(form.get("title") ?? "").trim(),
      description: String(form.get("description") ?? "").trim(),
      category_id: String(form.get("category") ?? ""),
      impact: String(form.get("impact") ?? ""),
    };
    if (!payload.title || !payload.description) {
      setError("Enter a title and description.");
      return;
    }
    const draft = JSON.stringify(payload);
    if (lastSubmission.current?.payload !== draft) {
      lastSubmission.current = { payload: draft, id: crypto.randomUUID() };
    }
    const controller = new AbortController();
    pending.current = controller;
    setSaving(true);
    setError("");
    try {
      const endpoint = original
        ? `/api/local/tickets/${encodeURIComponent(original.id)}/follow-ups`
        : "/api/local/tickets";
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
        body: JSON.stringify({ ...payload, request_id: lastSubmission.current.id }),
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;
      if (response.ok) {
        const ticket: SavedTicket = await response.json();
        if (!controller.signal.aborted) onSaved(ticket);
        return;
      }
      const { detail } = await response.json();
      if (controller.signal.aborted) return;
      setError(response.status === 401 ? "Your local token expired. Switch accounts to sign in again." :
        (response.status === 422 || response.status === 409 || response.status === 404) && typeof detail === "string" ? detail :
          response.status === 422 ? "Check the title, description, category, and impact." :
            response.status === 409 ? "This submission conflicts with an earlier ticket. Refresh My Tickets before trying again." :
              "Couldn’t save the ticket. Your draft is still here. Try submitting it again.");
    } catch {
      if (!controller.signal.aborted) setError("Couldn’t reach the server. Your draft is still here. Try submitting it again.");
    } finally {
      pending.current = null;
      if (!controller.signal.aborted) setSaving(false);
    }
  }

  return (
    <form className="panel ticket-form" aria-labelledby={headingId} onSubmit={submit}>
      <h2 id={headingId} ref={heading} tabIndex={-1}>{original ? "New linked follow-up" : "New Ticket"}</h2>
      {original && <p>Follow-up to <strong>{original.title}</strong>. The original ticket stays closed.</p>}
      <fieldset disabled={saving}>
        <legend className="sr-only">Ticket details</legend>
        <label>Title<input name="title" autoComplete="off" maxLength={120} required /></label>
        <div className="ticket-fields">
          <label>Category<select name="category" defaultValue="" disabled={categoryStatus !== "ready"} required>
            <option value="">Choose a category</option>
            {categories.map(category => <option key={category.id} value={category.id}>{category.name}</option>)}
          </select></label>
          <label>Impact<select name="impact" defaultValue="" required>
            <option value="">Choose an impact</option>
            <option value="minor">I can keep working normally</option>
            <option value="workaround">I can work around it</option>
            <option value="blocked">I cannot continue my work</option>
          </select></label>
        </div>
        <label>Description<textarea name="description" rows={5} maxLength={5000} required /></label>
      </fieldset>
      {categoryStatus === "loading" && <p role="status">Loading categories…</p>}
      {categoryStatus === "ready" && categories.length === 0 && <p role="status">No active categories are available.</p>}
      {categoryStatus === "failed" && <p role="alert">Couldn’t load categories. <button type="button" onClick={() => {
        setCategoryStatus("loading");
        setCategoryAttempt(attempt => attempt + 1);
      }}>Retry</button></p>}
      {error && <p role="alert">{error}</p>}
      <div className="form-row">
        <button className="primary" type="submit" disabled={saving || categoryStatus !== "ready" || !categories.length}>
          {saving ? "Submitting…" : original ? "Submit follow-up" : "Submit ticket"}
        </button>
        <button type="button" disabled={saving} onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}
