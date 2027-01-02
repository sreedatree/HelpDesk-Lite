"use client";

import { useRouter } from "next/navigation";
import TicketDetails from "./ticket-details";
import { useWorkspaceSession } from "./workspace-session";

export default function TicketDetailPage({ id }: { id: string }) {
  const router = useRouter();
  const { token, viewer, attachmentsEnabled, queueReturn, rememberQueue } = useWorkspaceSession();
  const back = () => router.push(queueReturn());
  if (!/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(id)) {
    return <><h1>Ticket details</h1><p role="alert">This ticket is unavailable.</p><button type="button" onClick={back}>Back to tickets</button></>;
  }
  const open = (next: string) => router.push(`/tickets/${encodeURIComponent(next)}`);
  return <TicketDetails key={id} id={id} token={token} viewer={viewer} attachmentsEnabled={attachmentsEnabled}
    onClose={back} onChanged={() => { /* The queue reloads when revisited. */ }}
    onArchived={() => router.push("/admin/archive")} onOpenRelated={open}
    onFollowupSaved={ticket => { rememberQueue("/tickets", ticket.id); open(ticket.id); }} />;
}
