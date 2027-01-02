import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:net";
import { once } from "node:events";

const ids = {
  ENTRA_TENANT_ID: "20000000-0000-4000-8000-000000000001",
  ENTRA_API_CLIENT_ID: "20000000-0000-4000-8000-000000000002",
  ENTRA_SPA_CLIENT_ID: "20000000-0000-4000-8000-000000000003",
};

async function freePort() {
  const server = createServer();
  server.listen(0, "127.0.0.1");
  await once(server, "listening");
  const port = server.address().port;
  server.close();
  await once(server, "close");
  return port;
}

async function check(environment, expectedPage, expectedProxy) {
  const port = await freePort();
  const child = spawn(process.execPath, ["node_modules/next/dist/bin/next", "start", "--hostname", "127.0.0.1", "--port", String(port)], {
    env: { ...process.env, HELPDESK_DEPLOYMENT: "local", HELPDESK_AUTH_MODE: "disabled",
      HELPDESK_PUBLIC_ORIGIN: "", HELPDESK_API_ORIGIN: "", ...environment },
    stdio: "ignore",
  });
  try {
    const address = `http://127.0.0.1:${port}`;
    let response;
    for (let attempt = 0; attempt < 100; attempt++) {
      if (child.exitCode !== null) throw new Error("The production server exited early.");
      try { response = await fetch(address); break; } catch { await new Promise(resolve => setTimeout(resolve, 100)); }
    }
    assert.ok(response, "The production server did not start.");
    assert.equal(response.status, 200);
    assert.match(await response.text(), expectedPage);
    // All workspace routes share the same runtime identity boundary, including
    // deep links that bypass the original root page.
    for (const path of ["/tickets", "/tickets/20000000-0000-4000-8000-000000000004",
      "/dashboard", "/admin/accounts", "/settings"]) {
      const deepLink = await fetch(address + path);
      assert.equal(deepLink.status, 200, path);
      assert.match(await deepLink.text(), expectedPage, path);
    }
    const proxy = await fetch(`${address}/api/local/me`);
    assert.equal(proxy.status, expectedProxy);
    if (environment.HELPDESK_DEPLOYMENT === "staging" && expectedProxy === 401) {
      const attachments = await fetch(`${address}/api/local/tickets/20000000-0000-4000-8000-000000000004/attachments`, {
        headers: { authorization: "Bearer fictional-token" },
      });
      assert.equal(attachments.status, 503, "Staging must not forward attachment requests.");
    }
    if (expectedProxy === 503) {
      const invalid = await fetch(`${address}/api/local/me`, { headers: { authorization: "Bearer fictional-token" } });
      assert.equal(invalid.status, 503, "A token must never be forwarded with incomplete staging configuration.");
    }
  } finally {
    child.kill("SIGTERM");
    if (child.exitCode === null) await once(child, "exit");
  }
}

await check({}, /Ticket access requires application sign-in/, 404);
await check({ HELPDESK_DEPLOYMENT: "staging", HELPDESK_AUTH_MODE: "entra" }, /Staging configuration is incomplete/, 503);
await check({
  HELPDESK_DEPLOYMENT: "staging", HELPDESK_AUTH_MODE: "entra",
  HELPDESK_PUBLIC_ORIGIN: "https://helpdesk-staging.example.org",
  HELPDESK_API_ORIGIN: "https://api-staging.example.org", ...ids,
}, /Sign in with Microsoft/, 401);
console.log("Production build staging configuration checks passed.");
