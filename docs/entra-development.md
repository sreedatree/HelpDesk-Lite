# Phase 6.5: Microsoft Entra development identity

## Scope and status

API access-token verification, first-sign-in account mapping, and an opt-in MSAL browser sign-in are implemented. The student confirmed the first live requester sign-in, ticket creation and sign-out/sign-in on December 23, 2026. Broader security and session acceptance is pending. Use only a development directory you control and fictional ticket data; never use school credentials or school data. The student's existing personal development directory is being used because an additional workforce tenant requires a paid license. Do not purchase a subscription for this exercise.

## Tenant setup (student action)

1. In [Microsoft Entra admin center](https://entra.microsoft.com/), verify that both app registrations are in the owner-controlled development directory, not a school directory.
2. API: HelpDesk Lite Dev API. Single tenant, no redirect URI. Expose the delegated scope `access_as_user` with Application ID URI `api://<API-client-id>`. In the manifest set `api.requestedAccessTokenVersion` to 2. Add the `acct` optional **access-token** claim using [token configuration](https://learn.microsoft.com/en-us/entra/identity-platform/optional-claims); request `name` if offered.
3. Client: HelpDesk Lite Dev Web. Single tenant, public single-page application with redirect URI `http://localhost:3000/auth/redirect`. Add only the custom API delegated scope; remove default Microsoft Graph User.Read if not needed. No client secrets, implicit grant, or application permissions.
4. In Enterprise applications, set **Assignment required?** to Yes on both registrations' enterprise applications. Create a separate non-admin member test account under Users, then assign that account to both applications. Do not grant it a directory administrator role. Because assignment-required applications do not allow user consent, grant administrator consent for the reviewed custom delegated permission only. Global administrators are not suitable for validating assignment restrictions.
5. Verify both registrations and the scope, redirect URI, token version and optional claim. The tenant UUID and two Application (client) IDs are the only configuration identifiers needed. Never paste passwords, access tokens or secrets into chat or Git.

## Isolated local database

Run from the repository root. Use the existing PostgreSQL roles (do not recreate them). Create the database once, as postgres. The existing demo database remains untouched.

```sh
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U postgres -d postgres -v ON_ERROR_STOP=1 \
  -c 'CREATE DATABASE helpdesk_entra_dev OWNER helpdesk_owner;'
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U postgres -d postgres -v ON_ERROR_STOP=1 \
  -c 'REVOKE CONNECT ON DATABASE helpdesk_entra_dev FROM PUBLIC; GRANT CONNECT ON DATABASE helpdesk_entra_dev TO helpdesk_app;'
```

Open a terminal in `api/`. Enter the existing schema-owner password when prompted. The commands below use zsh and do not place the password in shell history.

```sh
read -s "PGPASSWORD?Enter helpdesk_owner password: "; export PGPASSWORD
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_entra_dev \
  .venv/bin/python -m alembic upgrade head
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_owner -d helpdesk_entra_dev -f seeds/entra_dev_catalog.sql
unset PGPASSWORD
```

Stop if a command fails. Never run `seeds/local.sql` in this database. The catalog seed creates only two teams and two categories. The existing demo database's rollback-only migration 0026 lab remains a separate regression test (see [API README](../api/README.md#test-entra-account-mapping-migration-0026)).

## Start Entra development mode

Create the ignored file `.env.entra.local` at the repository root with shell exports for the tenant ID, API client ID, and SPA client ID:

```sh
export HELPDESK_AUTH_MODE=entra
export ENTRA_TENANT_ID='<tenant UUID>'
export ENTRA_API_CLIENT_ID='<API client UUID>'
export ENTRA_SPA_CLIENT_ID='<SPA client UUID>'
```

There are no secrets in this file; still keep real tenant identifiers out of the public repository. Verify it is ignored before adding any Git changes. In one terminal from `api/`:

```sh
source ../.env.entra.local
unset DEV_AUTH
read -s "PGPASSWORD?Enter helpdesk_app password: "; export PGPASSWORD
DATABASE_URL=postgresql+psycopg://helpdesk_app@127.0.0.1:5432/helpdesk_entra_dev \
  .venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8002 --no-proxy-headers
unset PGPASSWORD
```

Check `http://127.0.0.1:8002/ready` for a ready response. The API deliberately rejects any different database name, non-loopback host, or schema-owner role in Entra development mode. The demo service remains on port 8001.

Stop the existing frontend dev server (Ctrl+C in its terminal). From `web/`:

```sh
source ../.env.entra.local
npm run dev
```

This uses the installed Next CLI and avoids the local pnpm PATH issue. If pnpm is available, pnpm dev works with the same script.

Use exactly `http://localhost:3000`, not the numerical loopback address. The SPA uses authorization code with PKCE via MSAL's popup and redirect bridge, keeps the application session in memory, attempts silent renewal before expiration, and exposes local HelpDesk sign-out. Sign-out is not a global Microsoft logout. The Next.js development proxy forwards the access token only to port 8002 in Entra mode. There is no token-paste option in this mode.

## Acceptance checklist (first live milestone accepted; broader verification pending)

- [x] Sign in as the assigned non-admin test member (student-confirmed). Independently verify the initial grid contains no demo tickets and administrator controls are absent if not already checked.
- [x] Submit a fictional test ticket, sign out and sign in again (student-confirmed). Recheck reload behavior and verify the existing ticket/account UUID is retained if not already checked.
- [ ] Confirm an unassigned non-admin member cannot sign in; guest tokens, wrong scopes, ID tokens and incorrect audiences must be denied. Do not share or paste tokens.
- [ ] Confirm the existing demo flow still works: stop the web dev server, unset the four Entra environment variables, start `npm run dev` again and use the regular demo API on port 8001.
- [ ] Verify silent renewal, expired-session handling and run the separate rollback lab against the demo database after applying migration 0026 there.
- [x] Apply 0027, run the first-admin rollback lab, promote the explicitly selected account and verify its account audit history (student-confirmed).
- [ ] Verify all three live application roles. Additional member MFA enrollment is deferred; use the separate demo environment for role checks meanwhile. Attachment storage configuration and production deployment remain outstanding. No production release is authorized.

The signed v2 delegated access token must have the configured issuer, tenant, API audience, client ID, access_as_user scope, member acct claim, object ID and valid times. The database decides current role and active status, never token roles or email. New eligible users default to requester; repeat sign-ins preserve their UUID, display name, role, activation and account version.

## First HelpDesk administrator (migration 0027)

Entra authenticates the member; PostgreSQL assigns the HelpDesk role. A Microsoft directory administrator is not necessary. Choose an eligible member account in the owner-controlled development tenant, assign Default Access to both enterprise apps, then sign in to HelpDesk once to provision it as a requester. The student initially planned a dedicated member but deferred additional MFA enrollment and selected their eligible existing account instead; no Microsoft directory security settings were relaxed. Do not use a Global Administrator for assignment-denial testing. Copy its **user Object ID** from Entra ID > Users > that member's overview; do not use an application ID or email. Keep the existing requester account separate.

From api/, source the ignored configuration and apply the migration as the schema owner. The bootstrap lab must run **before** the real promotion. It creates synthetic accounts only within a rolled-back transaction and checks invalid targets, wrong tenant, revoked execution, one-time setup and audit integrity.

```sh
source ../.env.entra.local
read -s "PGPASSWORD?Enter helpdesk_owner password: "; export PGPASSWORD
MIGRATION_DATABASE_URL=postgresql+psycopg://helpdesk_owner@127.0.0.1:5432/helpdesk_entra_dev \
  .venv/bin/python -m alembic upgrade head
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_owner -d helpdesk_entra_dev -f ../tests/rls/entra_bootstrap.sql
unset PGPASSWORD
```

Expect the NOTICE and ROLLBACK. Stop if any step fails. The actual promotion is a separate operator action:

```sh
/Library/PostgreSQL/18/bin/psql -X -h 127.0.0.1 -U helpdesk_owner -d helpdesk_entra_dev -f scripts/bootstrap_entra_admin.sql
```

Enter the intended member's object ID; review the displayed account, then type PROMOTE only if the exact account is correct. The function fails closed if the target is absent, inactive, not a requester, belongs to a different tenant, or the one-time setup is closed. The application role cannot invoke it. A successful commit records an audit event and advances the account version. Restart the Entra API to load updated response models, sign out and sign back in as the new admin. Confirm Manage accounts, Manage teams, Manage categories and the audit event; the separate requester should still lack admin controls. A subsequent bootstrap must fail before any change. For further role changes use the existing admin UI, not the bootstrap procedure.
