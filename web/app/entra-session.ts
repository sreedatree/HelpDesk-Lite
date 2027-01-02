"use client";

import { PublicClientApplication, type AuthenticationResult, type AccountInfo } from "@azure/msal-browser";
import { entraOrigin, entraRedirectPath, entraScope, type EntraBrowserConfig } from "./entra-config";

export function createEntraClient(config: EntraBrowserConfig) {
  const origin = config.origin ?? entraOrigin;
  if (window.location.origin !== origin) throw new Error("Open the configured HelpDesk address for Microsoft sign-in.");
  return new PublicClientApplication({
    auth: {
      clientId: config.spaClient,
      authority: `https://login.microsoftonline.com/${config.tenant}`,
      redirectUri: origin + entraRedirectPath,
    },
    cache: { cacheLocation: "memoryStorage" },
  });
}

export type EntraSession = { account: AccountInfo; expiresAt: number };

function validate(result: AuthenticationResult, config: EntraBrowserConfig, previous?: AccountInfo) {
  const expiresAt = result.expiresOn?.getTime();
  if (!result.account || result.account.tenantId.toLowerCase() !== config.tenant.toLowerCase()
      || (previous && previous.homeAccountId !== result.account.homeAccountId)
      || !result.accessToken || !expiresAt || expiresAt <= Date.now() + 60_000) {
    throw new Error("No usable API access token.");
  }
  return { session: { account: result.account, expiresAt }, token: result.accessToken };
}

export async function loginEntra(client: PublicClientApplication, config: EntraBrowserConfig) {
  const result = await client.loginPopup({ scopes: [entraScope(config)], prompt: "select_account" });
  return validate(result, config);
}

export async function renewEntra(client: PublicClientApplication, config: EntraBrowserConfig, session: EntraSession) {
  const result = await client.acquireTokenSilent({ account: session.account, scopes: [entraScope(config)], forceRefresh: true });
  return validate(result, config, session.account);
}
