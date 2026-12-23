import assert from "node:assert/strict";
import test from "node:test";
import { entraOrigin, entraRedirectPath, entraScope, isEntraConfig } from "../app/entra-config.ts";

const config = {
  tenant: "20000000-0000-4000-8000-000000000001",
  apiClient: "20000000-0000-4000-8000-000000000002",
  spaClient: "20000000-0000-4000-8000-000000000003",
};
test("frontend uses the registered localhost bridge and API scope", () => {
  assert.equal(entraOrigin + entraRedirectPath, "http://localhost:3000/auth/redirect");
  assert.equal(entraScope(config), `api://${config.apiClient}/access_as_user`);
  assert.equal(isEntraConfig(config), true);
});
test("missing, zero, malformed and identical client IDs fail closed", () => {
  assert.equal(isEntraConfig({...config, tenant:""}), false);
  assert.equal(isEntraConfig({...config, apiClient:"not-a-uuid"}), false);
  assert.equal(isEntraConfig({...config, tenant:"00000000-0000-0000-0000-000000000000"}), false);
  assert.equal(isEntraConfig({...config, spaClient:config.apiClient.toUpperCase()}), false);
});
