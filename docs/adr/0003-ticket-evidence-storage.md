# ADR 0003: Local ticket evidence through the API

Status: accepted for the local development slice; production decision pending.

- Options: direct upload to private Azure Blob using a short-lived write grant and a completion request, or API-mediated bounded upload to private storage.
- Choice: API-mediated binary upload, maximum 5 MiB, to the loopback development launcher's private `api/uploads/` directory, with generated UUID object names rather than user filenames. Metadata and SHA-256 are in PostgreSQL. The directory is ignored by Git and is not a public web directory.
- Tradeoff: no Azure credentials or extra runtime dependency are needed for the learning workflow. The API and Next proxy both buffer bounded bytes; production needs privacy-safe upload metadata handling and access logs, request/rate limits, quotas, a durable object store, quarantine, malware scanning and orphan reconciliation. PNG chunk checks, JPEG marker checks and PDF header/xref checks are format screening, not full file validation or malware detection. Only synthetic files should be used.
- Consistency: the writer obtains the scoped parent lock, inserts or reuses metadata, then writes an atomic local object before committing the transaction. A failed commit can leave an unreachable orphan. An identical retry can restore a missing object; a changed retry is denied. Downloads reauthorize metadata and verify byte length and SHA-256, return an attachment (not inline), and never disclose a filesystem path.
- Test: oversized/disguised file rejected; valid example persists and downloads; Leo cannot read Maya's attachment even with both UUIDs; Jo's team scope applies; Ari can access visible tickets; closed tickets cannot accept new evidence; direct RLS lab rolls back fixtures.
- Production: use the planned Azure private container and quarantine/completion design from docs/design.md; require scanning and lifecycle cleanup before accepting actual user files.

- Phase 7.4 local emulator rehearsal: [Azurite](../azurite.md) verifies private containers, byte integrity and short-lived single-object create-only SAS using synthetic bytes and a disposable account. This does not change the existing filesystem implementation or approve production uploads. The production quarantine/completion and malware-scanning decisions remain open.
