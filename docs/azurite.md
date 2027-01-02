# Phase 7.4 | Azure Blob Storage development with Azurite

**User story:** As a developer, I want to rehearse private object storage and
time-limited upload permissions locally, so I can learn Azure storage without
an Azure subscription, a real storage account or sensitive ticket evidence.

Azurite is Microsoft's emulator for Azure Storage APIs. Blob Storage stores
objects (such as files) in containers. The application should store object
identifiers and metadata in PostgreSQL, not the file bytes themselves, and
authorize each request before giving access to private storage.

## Isolated architecture

- `compose.storage.yaml` runs Azurite **3.37.0** and a one-shot SDK probe on a
  distinct `helpdesk-lite-blob` internal network and named volume.
- The emulator publishes no ports to the host and has no connection to the
  PostgreSQL or live Entra environments. The storage check cannot reach cloud
  networks. The Docker build stage downloads only the locked SDK dependencies.
- The account and fixed key are fictional, emulator-only values. The SDK probe
  allowlists the explicit Docker endpoint and one loopback endpoint for native
  emulator testing. It will not accept a cloud URL or production credentials.
- Azure Storage Blob SDK **12.30.3** matches service API **2026-06-06** supported
  by Azurite 3.37.0. The newer 12.31.1 generates signatures for 2026-10-06,
  which this emulator release does not support. No skip-API-version-check flag.
- Each probe creates one uniquely named private container and removes that
  container in a finally block. It never lists or purges another user's data.
  The primary HelpDesk app still uses its existing local filesystem storage.

## What the probe tests

1. Create a private container and upload synthetic bytes with a UUID object key.
2. Perform an authorized download and verify size and SHA-256.
3. Reject a duplicate create-only operation without changing existing bytes.
4. Deny an anonymous download of an existing private object.
5. Generate a ten-minute, one-object, create-only Shared Access Signature (SAS).
6. Allow its intended upload; deny downloads, overwrites and writes to other
   objects; verify an expired SAS also fails.
7. Delete the original object, verify it no longer exists and clean up the
   uniquely named container.

The access grants are generated with an emulator-only shared key; the HTTP
protocol is permitted only in this isolated lab. No token value is printed.
Production should use HTTPS, workload identity and a reviewed user-delegation
or other narrowly scoped SAS design. A SAS is an authorization credential,
not a malware scan or a substitute for application authorization. Future work
must provide quarantine, real format/virus scanning, size and rate enforcement,
durable completion metadata, lifecycle cleanup and audit before real files are
allowed. This is not a direct-to-cloud upload feature and requires no migration.

## Run locally on Docker Desktop

From the repository root:

```sh
bash infrastructure/azurite/smoke.sh
```

Expected final line:

```text
Azurite smoke checks passed: private storage, integrity, scoped upload and cleanup.
```

View the separate project in Docker Desktop, or use:

```sh
docker compose -p helpdesk-lite-blob -f compose.storage.yaml ps
docker compose -p helpdesk-lite-blob -f compose.storage.yaml down
```

The one-shot check is removed after running. The emulator volume persists
unless deliberately removed. To remove only this fictional storage volume,
use the same `down` command with `--volumes`; this does not affect the
`helpdesk-lite-smoke` PostgreSQL volume. The hosted CI job removes its disposable
storage project automatically even if a check fails.

## Verification

Native local testing against Azurite 3.37.0 passed on December 25, 2026 using
the pinned SDK. The emulator ran on a temporary loopback listener and was
stopped afterward. Ruff, Compose CLI configuration validation, Bash syntax,
and pip-audit (no known vulnerabilities in the SDK lock at scan time) passed.
Docker daemon access is not available to the agent. On December 25, 2026, the
student confirmed local Docker Desktop and all seven hosted CI jobs passed
(commit 5a7316c). The hosted logs were not independently inspected. The seventh
Quality checks job runs the same probe. Base-image and Azurite internal Node package vulnerability
scanning are not covered by the Python SDK audit.

References: [Azurite emulator](https://learn.microsoft.com/en-us/azure/storage/common/storage-use-azurite),
[SDK connections](https://learn.microsoft.com/en-us/azure/storage/common/storage-connect-azurite),
[Azurite releases](https://github.com/Azure/Azurite/releases),
[Python Blob SDK](https://learn.microsoft.com/en-us/python/api/azure-storage-blob/).
