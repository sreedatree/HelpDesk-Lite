#!/usr/bin/env bash
# Isolated, fictional object store, separate from the HelpDesk database project.
set -euo pipefail
compose=(docker compose -p helpdesk-lite-blob -f compose.storage.yaml)
"${compose[@]}" config --quiet
"${compose[@]}" up -d --wait --wait-timeout 90 azurite
"${compose[@]}" run --rm --build --no-deps storage-check
