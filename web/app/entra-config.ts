export type EntraBrowserConfig = {
  tenant: string;
  apiClient: string;
  spaClient: string;
  origin?: string;
};

export const entraOrigin = "http://localhost:3000";
export const entraRedirectPath = "/auth/redirect";

export function isStagingOrigin(value: string): boolean {
  try {
    const url = new URL(value);
    return url.protocol === "https:" && !!url.hostname && !url.username && !url.password
      && url.hostname !== "localhost" && !url.hostname.endsWith(".localhost")
      && !/^(?:\d{1,3}\.){3}\d{1,3}$/.test(url.hostname) && !url.hostname.startsWith("[")
      && url.pathname === "/" && !url.search && !url.hash && url.origin === value;
  } catch {
    return false;
  }
}

export function isEntraConfig(value: EntraBrowserConfig): boolean {
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
  return [value.tenant, value.apiClient, value.spaClient].every(id => uuid.test(id) && id !== "00000000-0000-0000-0000-000000000000")
    && value.apiClient.toLowerCase() !== value.spaClient.toLowerCase()
    && (!value.origin || isStagingOrigin(value.origin));
}

export function entraScope(config: EntraBrowserConfig): string {
  return `api://${config.apiClient}/access_as_user`;
}

/** Only include known error codes and guidance, never tokens or raw provider messages. */
export function entraSignInError(error: unknown): string {
  const fallback = "Microsoft sign-in did not complete. Try again in Chrome or Edge at the HelpDesk address.";
  if (!error || typeof error !== "object") return fallback;
  const details = error as { errorCode?: unknown; message?: unknown; errorMessage?: unknown };
  const descriptions: Record<string, string> = {
    popup_window_error: "The Microsoft sign-in popup could not open. Allow popups for this HelpDesk site or try Chrome or Edge.",
    empty_window_error: "The Microsoft sign-in popup could not open. Allow popups for this HelpDesk site or try Chrome or Edge.",
    user_cancelled: "The Microsoft sign-in popup was closed before sign-in completed. Try again and keep it open.",
    interaction_in_progress: "A sign-in attempt is already in progress. Close any old Microsoft sign-in popups, reload HelpDesk and try again.",
    timed_out: "Microsoft sign-in timed out. Use Chrome or Edge at the HelpDesk address and try again.",
    redirect_bridge_empty_response: "The sign-in response could not reach HelpDesk. Reload the page and try the Microsoft popup again in Chrome or Edge.",
    hash_empty_error: "The sign-in response could not reach HelpDesk. Reload and try again.",
    no_network_connectivity: "Microsoft sign-in could not reach the network. Check your connection and try again.",
    network_error: "Microsoft sign-in could not reach the network. Check your connection and try again.",
    consent_required: "Microsoft requires consent for the HelpDesk API permission. Check the app consent in Entra.",
    access_denied: "Microsoft denied access. Make sure you use an assigned HelpDesk account.",
    login_required: "Microsoft needs a fresh sign-in. Try again with an assigned account.",
  };
  const code = typeof details.errorCode === "string" && Object.hasOwn(descriptions, details.errorCode)
    ? details.errorCode : undefined;
  const providerCode = [details.errorMessage, details.message]
    .filter((value): value is string => typeof value === "string")
    .map(value => value.match(/\bAADSTS[0-9]{4,8}\b/)?.[0])
    .find(Boolean);
  const message = code ? descriptions[code] : details.message === "No usable API access token."
    ? "Microsoft did not return a usable HelpDesk API token. Check the assigned account and try again."
    : fallback;
  const diagnostic = [code, providerCode].filter(Boolean).join(", ");
  return diagnostic ? message + " (Code: " + diagnostic + ")" : message;
}
