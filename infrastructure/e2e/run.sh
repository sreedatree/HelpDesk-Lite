#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
root="$(pwd)"
python="$root/api/.venv/bin/python"
compose=(docker compose -p helpdesk-lite-e2e -f compose.e2e.yaml)
preview=0
if [[ "${1:-}" == "--preview" ]]; then
  if [[ "$#" != 1 ]]; then
    echo "Use --preview by itself; Playwright arguments are for test runs only." >&2
    exit 2
  fi
  preview=1
fi

command -v docker >/dev/null
command -v pnpm >/dev/null
test -x "$python" || { echo "Install the API development dependencies in api/.venv first." >&2; exit 1; }
# Refuse to reuse a database or a running local application.
"$python" - <<'PY'
import socket
for port in (8001, 13001, 15434):
    with socket.socket() as listener:
        # Match the server's ability to reuse an address after TCP TIME_WAIT.
        # Listening (not just binding) still rejects a live server.
        listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            listener.bind(("127.0.0.1", port))
            listener.listen(1)
        except OSError as exc:
            raise SystemExit(f"Port {port} is not available ({exc}). Stop your own listener and retry.")
PY
existing_containers="$("${compose[@]}" ps -aq)"
existing_volumes="$(docker volume ls -q --filter name=helpdesk-lite-e2e_postgres-data)"
if [[ -n "$existing_containers" || -n "$existing_volumes" ]]; then
  echo "An existing browser-test project or volume was found. Inspect it before retrying." >&2
  exit 1
fi

temp="$(mktemp -d)"
firefox_home=""
api_pid=""
remove_temporary() {
  local path="$1"
  for attempt in 1 2 3 4 5; do
    if rm -rf "$path" 2>/dev/null; then
      return 0
    fi
    sleep 1
  done
  echo "Could not remove the disposable test directory $path. Inspect it after Firefox exits." >&2
  return 1
}
cleanup() {
  local result=$?
  trap - EXIT
  if [[ -n "$api_pid" ]]; then
    kill "$api_pid" 2>/dev/null || true
    wait "$api_pid" 2>/dev/null || true
  fi
  "${compose[@]}" down --volumes --remove-orphans || result=1
  remove_temporary "$temp" || result=1
  if [[ -n "$firefox_home" ]]; then
    # macOS may protect Firefox-created app-data folders after the process exits.
    # This separate directory never holds the demo tokens or attachment files.
    remove_temporary "$firefox_home" || \
      echo "The Firefox-only app-data directory remains; browser test results are unaffected." >&2
  fi
  exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

"${compose[@]}" up -d --wait --wait-timeout 120 postgres
(
  cd api
  export MIGRATION_DATABASE_URL="postgresql+psycopg://helpdesk_owner:e2e_owner_only@127.0.0.1:15434/helpdesk_lite"
  "$python" -m alembic upgrade head
  "$python" -m alembic current --check-heads
)
"${compose[@]}" exec -T -e PGPASSWORD=e2e_owner_only postgres \
  psql -X -h 127.0.0.1 -U helpdesk_owner -d helpdesk_lite -v ON_ERROR_STOP=1 -f - < api/seeds/local.sql
(
  cd api
  exec env DEV_AUTH=1 HELPDESK_AUTH_MODE=disabled APP_ENV=local E2E_UPLOADS_DIR="$temp/uploads" \
    DATABASE_URL="postgresql+psycopg://helpdesk_app:e2e_runtime_only@127.0.0.1:15434/helpdesk_lite" \
    "$python" "$root/infrastructure/e2e/serve_api.py"
) > "$temp/api.log" 2>&1 &
api_pid=$!
ready=0
for ((attempt=0; attempt<60; attempt++)); do
  kill -0 "$api_pid" 2>/dev/null || break
  if curl --silent --fail --max-time 2 http://127.0.0.1:8001/ready >/dev/null \
    && grep -q '^Ari Swagger token:' "$temp/api.log"; then
    ready=1
    break
  fi
  sleep 1
done
if [[ "$ready" != 1 ]]; then
  echo "The disposable API did not become ready. Check ports and dependencies." >&2
  exit 1
fi
# Interactive preview uses the same disposable database and cleanup as the tests.
if [[ "$preview" == 1 ]]; then
  printf '\nHelpDesk Lite preview: http://127.0.0.1:13001\n'
  printf 'Copy one fictional account token below into the local sign-in form.\n'
  grep -E '^(Maya|Leo|Jo|Kim|Ari) Swagger token: [A-Za-z0-9_-]+$' "$temp/api.log"
  printf '\nKeep this Terminal open. Press Ctrl+C to stop and discard preview data.\n\n'
  env HELPDESK_DEPLOYMENT=local HELPDESK_AUTH_MODE=disabled HELPDESK_KENDO=0 NEXT_TELEMETRY_DISABLED=1 \
    pnpm --dir web exec next dev --hostname 127.0.0.1 --port 13001
  exit 0
fi
# Generated tokens stay in a private temporary log and are never CI artifacts.
# macOS Bash 3.2 treats an empty array expansion as unbound under set -u.
browser_env=(E2E_TOKENS_FILE="$temp/api.log")
if [[ "${E2E_BROWSER:-chromium}" == "firefox" && "$(uname -s)" == "Darwin" ]]; then
  # macOS 27 may deny bundled Firefox access to the normal Firefox app-data root.
  # Keep Firefox's app data apart from the temporary log containing demo tokens.
  firefox_home="$(mktemp -d)"
  browser_env+=(CFFIXED_USER_HOME="$firefox_home")
fi
env "${browser_env[@]}" pnpm --dir web test:e2e "$@"
