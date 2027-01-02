import assert from "node:assert/strict";
import test from "node:test";
import { entraOrigin, entraRedirectPath, entraScope, isEntraConfig, isStagingOrigin, entraSignInError } from "../app/entra-config.ts";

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

test("staging origin requires an exact HTTPS origin", () => {
  assert.equal(isStagingOrigin("https://helpdesk-staging.example.org"), true);
  for (const value of ["", "http://helpdesk-staging.example.org", "https://example.org/path",
    "https://example.org/", "https://user:pass@example.org", "https://example.org?x=1",
    "https://example.org#fragment", "https://example.org.evil.invalid/redirect",
    "https://localhost", "https://127.0.0.1", "https://[::1]"]) {
    assert.equal(isStagingOrigin(value), false, value);
  }
  assert.equal(isEntraConfig({ ...config, origin: "https://helpdesk-staging.example.org" }), true);
  assert.equal(isEntraConfig({ ...config, origin: "http://helpdesk-staging.example.org" }), false);
});

test("sign-in errors provide only safe diagnostic codes, not provider details", () => {
  assert.match(entraSignInError({errorCode:"popup_window_error"}), /Allow popups/);
  assert.match(entraSignInError({errorCode:"user_cancelled"}), /closed before sign-in/);
  const message = entraSignInError({errorCode:"access_denied", errorMessage:"AADSTS50105 private token or email"});
  assert.match(message, /AADSTS50105/);
  assert.doesNotMatch(message, /private token|email/);
  assert.doesNotMatch(entraSignInError({errorCode:"secret-or-token"}), /secret-or-token/);
  assert.doesNotMatch(entraSignInError({errorCode:"constructor"}), /native code/);
});
