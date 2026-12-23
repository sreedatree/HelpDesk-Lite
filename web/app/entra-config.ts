export type EntraBrowserConfig = {
  tenant: string;
  apiClient: string;
  spaClient: string;
};

export const entraOrigin = "http://localhost:3000";
export const entraRedirectPath = "/auth/redirect";

export function isEntraConfig(value: EntraBrowserConfig): boolean {
  const uuid = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
  return [value.tenant, value.apiClient, value.spaClient].every(id => uuid.test(id) && id !== "00000000-0000-0000-0000-000000000000")
    && value.apiClient.toLowerCase() !== value.spaClient.toLowerCase();
}

export function entraScope(config: EntraBrowserConfig): string {
  return `api://${config.apiClient}/access_as_user`;
}
