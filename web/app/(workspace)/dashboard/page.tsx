"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import OperationalCounts from "../../operational-counts";
import { operationalCountQuery, defaultSort, queuePath } from "../../ticket-query";
import { useWorkspaceSession } from "../../workspace-session";

export default function Dashboard() {
  const { viewer, token, queueReturn } = useWorkspaceSession();
  const router = useRouter();
  const [refresh, setRefresh] = useState(0);
  return <>
    <div className="heading"><div><h1>Dashboard</h1><p>Your support workspace.</p></div>
      <button className="primary" onClick={() => router.push(queueReturn())}>View ticket queue</button></div>
    {viewer?.role === "admin" && <OperationalCounts token={token} refresh={refresh}
      onRefresh={() => setRefresh(value => value + 1)}
      onSelect={filter => router.push(queuePath("/tickets", operationalCountQuery(filter, defaultSort)))} />}
    {viewer?.role !== "admin" && <section className="panel workspace-intro"><h2>{viewer?.role === "agent" ? "Support queue" : "My requests"}</h2>
      <p>{viewer?.role === "agent" ? "Review assigned and team tickets, manage priorities and resolve issues." : "Report an issue, follow responses and keep track of your requests."}</p>
      <button onClick={() => router.push(queueReturn())}>Open tickets</button></section>}
  </>;
}
