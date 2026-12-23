import TicketsPage from "./tickets-client";
import { isEntraConfig } from "./entra-config";

export default function Page() {
  if (process.env.NODE_ENV !== "development") {
    return (
      <main>
        <h1>HelpDesk Lite</h1>
        <p>Ticket access requires application sign-in.</p>
      </main>
    );
  }

  const mode = process.env.HELPDESK_AUTH_MODE ?? "disabled";
  const config = mode === "entra" ? {
    tenant: process.env.ENTRA_TENANT_ID ?? "",
    apiClient: process.env.ENTRA_API_CLIENT_ID ?? "",
    spaClient: process.env.ENTRA_SPA_CLIENT_ID ?? "",
  } : undefined;
  if ((mode !== "disabled" && mode !== "entra") || (config && !isEntraConfig(config))) {
    return <main><h1>HelpDesk Lite</h1><p>Identity configuration is incomplete. Check the development environment.</p></main>;
  }
  return <TicketsPage useKendo={process.env.HELPDESK_KENDO === "1"} entraConfig={config} />;
}
