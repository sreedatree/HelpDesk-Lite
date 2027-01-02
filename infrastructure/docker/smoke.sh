#!/usr/bin/env bash
# Run only against the fictional Docker Compose project from the repository root.
set -euo pipefail

compose=(docker compose -p helpdesk-lite-smoke -f compose.yaml)
# Wait for the one-shot migration job and both HTTP services.
"${compose[@]}" up -d --build --wait --wait-timeout 180

# Explicit check of successful migration and isolated seeded RLS.
"${compose[@]}" run --rm --no-deps migrate python -m alembic current --check-heads
"${compose[@]}" exec -T -e PGPASSWORD=compose_owner_only postgres \
  psql -X -h 127.0.0.1 -U helpdesk_owner -d helpdesk_lite -v ON_ERROR_STOP=1 -f - < api/seeds/local.sql
result=$("${compose[@]}" exec -T -e PGPASSWORD=compose_runtime_only postgres \
  psql -X -h 127.0.0.1 -U helpdesk_app -d helpdesk_lite -v ON_ERROR_STOP=1 -Atc \
  "SELECT row_security_active('public.tickets'), count(*) FROM public.tickets")
test "$result" = "t|0"

curl --fail --silent --show-error --max-time 10 http://127.0.0.1:18001/health | grep -F '{"status":"ok"}'
curl --fail --silent --show-error --max-time 10 http://127.0.0.1:18001/ready | grep -F '{"status":"ready"}'
test "$(curl -sS --max-time 10 -o /dev/null -w '%{http_code}' http://127.0.0.1:18001/api/v1/tickets)" = "401"
page=$(curl --fail --silent --show-error --max-time 10 http://127.0.0.1:13000/)
case "$page" in
  *"Ticket access requires application sign-in."*) ;;
  *) echo "Expected the production-mode sign-in placeholder" >&2; exit 1 ;;
esac
test "$(curl -sS --max-time 10 -o /dev/null -w '%{http_code}' http://127.0.0.1:13000/api/local/me)" = "404"

printf '\nContainer smoke checks passed: migrations, RLS, API readiness and fail-closed web.\n'
