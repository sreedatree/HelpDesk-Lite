# Azure staging preparation

**Status (January 1, 2027): paused.** The attempted Azure PostgreSQL deployments failed due to SKU/region capacity restrictions. The student removed the staging resource group and confirmed it no longer exists. Preserve Entra registrations and the local staging configuration. The instructions below are historical preparation, not an active provisioning task. Review provider, budget, remaining subscription charges and networking before resuming.

This is the first configuration slice for an Azure staging environment. It does
not provision Azure resources or authorize real school accounts, real tickets or
file uploads. The current local demo remains separate. Staging should use only
fictional data and an owner-controlled Entra directory until the release gates
below are met.

## Runtime boundary

The same production web image keeps its sign-in-required placeholder by default.
Only an explicit `HELPDESK_DEPLOYMENT=staging` with valid Entra IDs, fixed HTTPS
site and API origins enables the ticket UI at runtime. The web server relays
Bearer tokens only to the configured API origin. The browser cannot choose the
upstream URL. Unknown or incomplete modes fail closed. The local development
proxy still uses loopback ports 8001 and 8002.

The API accepts staging mode only with Entra authentication, a separate
`helpdesk_staging` database, the restricted `helpdesk_app` role, a password and
`sslmode=verify-full`. Schema migrations use a different owner identity. Demo
authentication is forbidden in staging. The current attachment endpoints stay
unavailable because they require local-only storage. The UI explains that
attachments are unavailable, and the web proxy rejects attachment requests
before forwarding tokens. The API also rejects all attachment routes in
staging, even if local storage is accidentally configured; do not accept files.

| Component | Runtime setting | Example shape |
| --- | --- | --- |
| Both | `HELPDESK_DEPLOYMENT=staging`, `HELPDESK_AUTH_MODE=entra` | Explicit opt-in |
| Both | `ENTRA_TENANT_ID`, `ENTRA_API_CLIENT_ID`, `ENTRA_SPA_CLIENT_ID` | Three distinct staging app/tenant UUIDs |
| Web | `HELPDESK_PUBLIC_ORIGIN` | `https://helpdesk-staging.example.org` |
| Web | `HELPDESK_API_ORIGIN` | `https://api-staging.example.org` |
| API | `DATABASE_URL` | `postgresql+psycopg://helpdesk_app:<secret>@<db-host>/helpdesk_staging?sslmode=verify-full` |

Use real Azure-assigned hostnames rather than the example domains. Store the
database password in a managed secret, never in Git, container images, shell
history or a chat message. Web app configuration contains public IDs and fixed
origins, not a client secret. Set the SPA redirect URI to the exact public web
origin plus `/auth/redirect`. Use delegated `access_as_user` for the API and
require assignment on both enterprise applications. The API should have
private ingress where the web host can reach it, or a tightly scoped ingress
policy. Keep database and Blob network access private. Configure the custom
domain, TLS, budget alert and logs before inviting any testers.

## Request diagnostics

In staging the API generates a new `X-Request-ID` for each response and logs
that ID, method, route template, status and elapsed milliseconds. It ignores
client-supplied IDs and does not log the URL, query string, headers, request
body, ticket ID or access token. Unmatched URLs are logged as `unmatched`. The
web proxy forwards a valid API-generated ID to the browser on proxied responses,
so a failed request can be matched with the API log. Proxy failures that never
reach the API have no API request ID.
The packaged API disables Uvicorn's default access log because it would include
the raw URL and query string. If a different process launcher, ingress or log
collector is used, configure its access logs to omit those fields as well.
This is a local logging boundary, not an Azure Monitor deployment or a tested
retention/alert policy.

## Verification before a live staging launch

1. Review Azure subscription, region and expected cost before creating billed
   resources. Create separate staging app registrations and a restricted
   database role. Apply migrations with a separate owner role.
2. Check the app starts only with the exact intended settings. `node
   scripts/check-staging-build.mjs` runs after `pnpm build` from `web/` and
   proves the production placeholder, incomplete staging denial, configured
   sign-in page and unsigned proxy denial without using real credentials.
3. On the deployed hosts, check `/ready`, unsigned API rejection, wrong audience,
   tenant, scope, unassigned account and inactive account denial. Test requester,
   agent and admin with separate assigned members, silent renewal and expiry.
4. Verify RLS with the restricted role, backup and restore to a separate
   database, rollback to a prior image, telemetry without token/body leakage,
   and rate limits. Run the browser suite against disposable data.
5. Keep attachment upload/download unavailable until private Blob storage,
   quarantine, malware scanning, quotas and orphan cleanup are implemented and
   tested. Complete the live Entra acceptance checklist before any production
   release or real user invitation.

No Azure deployment or production release is claimed by this configuration
slice. The Docker smoke stack is still a separate packaging rehearsal.
The configuration slice passed all eight jobs in [GitHub Actions run #17](https://github.com/sreedatree/HelpDesk-Lite/actions/runs/52197019531)
on commit `b28e8c9`, including the production build smoke test.
The API attachment denial also passed all eight jobs in [run #21](https://github.com/sreedatree/HelpDesk-Lite/actions/runs/52201291675)
on commit `aacf9f0`.
The request diagnostics slice passed all eight jobs in [run #23](https://github.com/sreedatree/HelpDesk-Lite/actions/runs/52202210100)
on commit `cef2054`.
