"use client";

import { useRouter } from "next/navigation";
import AdminAccounts from "./admin-accounts";
import AdminTeams from "./admin-teams";
import AdminCategories from "./admin-categories";
import TicketArchive from "./ticket-archive";
import { useWorkspaceSession } from "./workspace-session";

export default function AdminWorkspace({ section }: { section: string }) {
  const router = useRouter();
  const { token, viewer, switchAccount, queueReturn } = useWorkspaceSession();
  const onExit = () => router.push(queueReturn());
  if (viewer?.role !== "admin") return <><h1>Administration</h1><p role="alert">This page is not available to your account.</p><button onClick={onExit}>Back to tickets</button></>;
  switch (section) {
    case "accounts": return <AdminAccounts token={token} viewerId={viewer.id} onExit={onExit} onSelfChanged={switchAccount} />;
    case "teams": return <AdminTeams token={token} onExit={onExit} />;
    case "categories": return <AdminCategories token={token} onExit={onExit} />;
    case "archive": return <TicketArchive token={token} onExit={onExit} />;
    default: return <><h1>Administration</h1><p>Page not found.</p><button onClick={onExit}>Back to tickets</button></>;
  }
}
