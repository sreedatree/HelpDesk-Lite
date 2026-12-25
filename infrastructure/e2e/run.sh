#!/usr/bin/env bash
set -euo pipefail
umask 077
cd "$(dirname "$0")/../.."
root="$(pwd)"
python="$root/api/.venv/bin/python"
compose=(docker compose -p helpdesk-lite-e2e -f compose.e2e.yaml)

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
api_pid=""
cleanup() {
  if [[ -n "$api_pid" ]]; then
    kill "$api_pid" 2>/dev/null || true
    wait "$api_pid" 2>/dev/null || true
  fi
  rm -rf "$temp"
  "${compose[@]}" down --volumes --remove-orphans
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
# Generated tokens stay in a private temporary log and are never CI artifacts.
E2E_TOKENS_FILE="$temp/api.log" pnpm --dir web test:e2e "$@"
