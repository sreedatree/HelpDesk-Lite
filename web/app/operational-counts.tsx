"use client";

import { useEffect, useState } from "react";

import type { CountFilter } from "./ticket-query";

type Counts = Record<CountFilter, number> & { as_of: string };

const statusCards: { key: CountFilter; label: string }[] = [
  { key: "total", label: "Total tickets" },
  { key: "open", label: "Open" },
  { key: "in_progress", label: "In progress" },
  { key: "closed", label: "Closed" },
  { key: "overdue", label: "Overdue" },
];

const priorityCards: { key: CountFilter; label: string }[] = [
  { key: "high", label: "High" },
  { key: "normal", label: "Normal" },
  { key: "low", label: "Low" },
  { key: "awaiting_triage", label: "Awaiting triage" },
];

export default function OperationalCounts({ token, refresh, onSelect, onRefresh }: {
  token: string;
  refresh: number;
  onSelect: (filter: CountFilter) => void;
  onRefresh: () => void;
}) {
  const [result, setResult] = useState<{ data?: Counts; error?: string; token: string; refresh: number } | null>(null);
  const current = result?.token === token && result.refresh === refresh ? result : null;

  useEffect(() => {
    const abort = new AbortController();
    async function load() {
      try {
        const response = await fetch("/api/local/tickets/operational-counts", {
          signal: abort.signal,
          headers: { Authorization: `Bearer ${token}` },
          cache: "no-store",
        });
        const payload = await response.json();
        if (!response.ok) throw new Error(typeof payload.detail === "string" ? payload.detail : "Could not load ticket counts.");
        if (!abort.signal.aborted) setResult({ data: payload, token, refresh });
      } catch (error) {
        if (!abort.signal.aborted) setResult({
          error: error instanceof Error ? error.message : "Could not load ticket counts.",
          token, refresh,
        });
      }
    }
    void load();
    return () => abort.abort();
  }, [token, refresh]);

  function cards(items: typeof statusCards) {
    return <div className="operational-count-grid">{items.map(({ key, label }) =>
      <button className="operational-count-card" data-count={key} key={key} type="button"
        onClick={() => onSelect(key)} disabled={!current?.data}
        aria-label={`View ${label.toLowerCase()}: ${current?.data?.[key] ?? "unavailable"}`}>
        <span>{label}</span>
        <strong>{current?.data?.[key].toLocaleString() ?? "..."}</strong>
      </button>
    )}</div>;
  }

  return <section className="panel operational-counts" aria-labelledby="operational-counts-heading">
    <div className="heading">
      <div><h2 id="operational-counts-heading">Queue overview</h2>
        <p>All non-archived tickets. Select a count to replace the current queue filters.</p></div>
      <button type="button" onClick={onRefresh}>Refresh counts and queue</button>
    </div>
    {!current && <p role="status">Loading counts…</p>}
    {current?.error && <p role="alert">{current.error}</p>}
    <div aria-label="Status and overdue">{cards(statusCards)}</div>
    <h3>By priority</h3>
    {cards(priorityCards)}
    {current?.data && <p className="operational-count-note">As of <time dateTime={current.data.as_of}>
      {new Date(current.data.as_of).toLocaleString()}</time>. Overdue is a subset of open and in-progress tickets.</p>}
  </section>;
}
