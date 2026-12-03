#!/usr/bin/env bash
# Start the whole local stack in one command:
#   1. load .env (GROQ_API_KEY) into the environment the Dapr sidecars inherit
#   2. start Postgres + Mailpit (docker compose)
#   3. run every app + sidecar from dapr.yaml (Ctrl-C or `dapr stop -f .` stops them)
# Usage: scripts/dev-up.sh
set -euo pipefail
cd "$(dirname "$0")/.."

if [ ! -f .env ]; then
  echo "error: .env not found. Run: cp .env.example .env  and set GROQ_API_KEY" >&2
  exit 1
fi
set -a
# shellcheck disable=SC1091
. ./.env
set +a
if [ -z "${GROQ_API_KEY:-}" ]; then
  echo "error: GROQ_API_KEY is empty in .env (the agents' llm component needs it)" >&2
  exit 1
fi

# An old stack still holding the ports makes the new apps exit silently.
busy=$(ss -ltn 2>/dev/null | grep -oE ':(800[0-6]|801[1-3])\b' | sort -u | tr '\n' ' ' || true)
if [ -n "$busy" ]; then
  echo "error: ports already in use: $busy- stop the old stack first: dapr stop -f ." >&2
  exit 1
fi

docker compose -f docker-compose.dev.yml up -d --wait
exec dapr run -f .
