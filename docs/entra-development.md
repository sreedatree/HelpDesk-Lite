# Phase 6.5: Microsoft Entra development identity

## Scope and status

The first slice implements API access-token verification and first-sign-in account mapping. Until a live tenant and database are configured and tested, the browser remains in fictional local-account mode. Do not use real students, school credentials or school data. No client secret is needed for the planned public browser client.

## Tenant setup (student action)

1. Visit [Microsoft Entra admin center](https://entra.microsoft.com/) and sign in to a development Microsoft/Azure account you control. Do not use your school's administrator account.
2. Check whether there is a dedicated workforce development directory. If not, follow Microsoft's [create a tenant quickstart](https://learn.microsoft.com/en-us/entra/fundamentals/sign-up-organization). Suggested organization name: HelpDesk Lite Dev. Microsoft currently restricts creating additional workforce tenants to paid customers; free/trial users may need to sign up for a new free account. Stop before any paid purchase or subscription commitment.
3. Under Entra ID > Overview, copy the Tenant ID. Confirm that the directory is the development directory, not your school's directory.
4. When ready, create two single-tenant app registrations following the [web API setup](https://learn.microsoft.com/en-us/entra/msidweb/getting-started/quickstart-webapi) and [API permission setup](https://learn.microsoft.com/en-us/entra/identity-platform/quickstart-configure-app-access-web-apis).
   - API: HelpDesk Lite Dev API. No redirect URI. Expose the delegated scope `access_as_user` with Application ID URI `api://<API-client-id>`. In the manifest set `api.requestedAccessTokenVersion` to 2. Add the `acct` optional **access-token** claim using [token configuration](https://learn.microsoft.com/en-us/entra/identity-platform/optional-claims). Also request the optional `name` access-token claim if offered; otherwise the app uses a generic display name.
   - Client: HelpDesk Lite Dev Web. Single tenant, public single-page app; add permission for the Dev API delegated scope only. Configure redirect URI together with the forthcoming browser implementation. Do not create secrets or configure application permissions.
5. Require explicit user assignment on the API enterprise application and restrict access to fictional development member accounts. Verify assignment behavior before allowing any live sign-in. Guest access is denied by the API. Use an owner-controlled development identity for configuration, not real school users.

Only the tenant UUID and the two Application (client) IDs are needed for app configuration. Never paste passwords, access tokens or secrets into chat or Git.

## Backend configuration (not yet live-accepted)

Use a separate empty PostgreSQL database with the same owner/app role boundary and migrations, not the seeded demo database. The API refuses account resolution when users from a different tenant exist. No demo seeds in the real-identity database. Initial administrator bootstrap, browser sign-in, session renewal/sign-out and storage configuration are follow-up tasks, not completed in this slice.

Set `HELPDESK_AUTH_MODE=entra`, `ENTRA_TENANT_ID`, `ENTRA_API_CLIENT_ID`, `ENTRA_SPA_CLIENT_ID` and `DATABASE_URL` in the API process environment. Start the regular `app.main:app` API, not `app.dev`. Do not set `DEV_AUTH=1`. Unconfigured normal API continues to deny protected requests. The demo launcher remains separate.

The signed v2 delegated access token must have the configured issuer, tenant, API audience, client ID, access_as_user scope, member acct claim, object ID and valid times. ID tokens, app-only tokens and guest tokens do not qualify. The database decides the current role and active status, never token roles or email. New eligible users default to requester; repeated sign-ins preserve their UUID, display name, role, activation and account version. The initial admin workflow is deliberately not enabled yet. No production release is authorized.
