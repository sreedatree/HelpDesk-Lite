import { SessionProvider } from "../workspace-session";
import { WorkspacePreferencesProvider } from "../workspace-preferences";
import WorkspaceShell from "../workspace-shell";
import { connection } from "next/server";
import { isEntraConfig, isStagingOrigin } from "../entra-config";

export default async function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  // Runtime configuration must be read after build when one image is promoted.
  await connection();
  const deployment = process.env.HELPDESK_DEPLOYMENT ?? "local";
  const staging = deployment === "staging" && process.env.NODE_ENV === "production";
  if (deployment !== "local" && !staging) {
    return <main><h1>HelpDesk Lite</h1><p>Deployment configuration is invalid.</p></main>;
  }
  if (process.env.NODE_ENV !== "development" && !staging) {
    return (
      <main>
        <h1>HelpDesk Lite</h1>
        <p>Ticket access requires application sign-in.</p>
      </main>
    );
  }

  const mode = process.env.HELPDESK_AUTH_MODE ?? "disabled";
  const origin = process.env.HELPDESK_PUBLIC_ORIGIN ?? "";
  const upstream = process.env.HELPDESK_API_ORIGIN ?? "";
  if (staging && (mode !== "entra" || !isStagingOrigin(origin) || !isStagingOrigin(upstream))) {
    return <main><h1>HelpDesk Lite</h1><p>Staging configuration is incomplete.</p></main>;
  }
  const config = mode === "entra" ? {
    tenant: process.env.ENTRA_TENANT_ID ?? "",
    apiClient: process.env.ENTRA_API_CLIENT_ID ?? "",
    spaClient: process.env.ENTRA_SPA_CLIENT_ID ?? "",
    ...(staging ? { origin } : {}),
  } : undefined;
  if ((mode !== "disabled" && mode !== "entra") || (config && !isEntraConfig(config))) {
    return <main><h1>HelpDesk Lite</h1><p>Identity configuration is incomplete. Check the development environment.</p></main>;
  }
  return <SessionProvider useKendo={process.env.HELPDESK_KENDO === "1"} entraConfig={config}
    attachmentsEnabled={!staging}><WorkspacePreferencesProvider><WorkspaceShell>{children}</WorkspaceShell></WorkspacePreferencesProvider></SessionProvider>;
}
