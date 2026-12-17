#!/usr/bin/env bash
# Load test (M5 step 13): N intents approved at once, so the seller agents receive many turns and KEDA scales them.
#   GATEWAY_URL=http://localhost/api scripts/load.sh [count] [maxAmount] [minRamGb]     e.g. ... load.sh 6 850 8
# Every intent is a real purchase attempt (signed mandate). A low maxAmount gives negotiations that rarely end in a
# deal (no stock or money used); run scripts/wallet-reset.sh afterwards if one did.
set -euo pipefail
GW=${GATEWAY_URL:-http://localhost:8000}
N=${1:-6}
MAX=${2:-850}
RAM=${3:-8}
EMAIL=${SMOKE_EMAIL:-buyer@agentbazaar.local}
PASSWORD=${SEED_USER_PASSWORD:-demo1234}

TOKEN=$(curl -sf -X POST "$GW/auth/login" -H 'content-type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" | jq -r .accessToken)
AUTH="Authorization: Bearer $TOKEN"
get() { curl -sf "$GW$1" -H "$AUTH"; }

IDS=()
for _ in $(seq 1 "$N"); do
  IID=$(curl -sf -X POST "$GW/intents" -H "$AUTH" -H 'content-type: application/json' \
    -d "{\"category\":\"laptops\",\"maxAmount\":\"$MAX\",\"minRamGb\":$RAM}" | jq -r .mandate.intentId)
  curl -sf -X POST "$GW/intents/$IID/approve" -H "$AUTH" >/dev/null
  IDS+=("$IID")
done
START=$(date +%s)
echo "$(date +%T) $N intents approved (max $MAX TND, >= $RAM GB): ${IDS[*]}"

for _ in $(seq 1 72); do
  sleep 5
  DONE=0
  for IID in "${IDS[@]}"; do
    case $(get "/intents/$IID" 2>/dev/null | jq -r '.status // "STARTING"') in DECIDED|NO_DEAL) DONE=$((DONE + 1)) ;; esac
  done
  [ "$DONE" -eq "$N" ] && break
done
echo "$(date +%T) $DONE/$N intents finished after $(($(date +%s) - START)) s"
for IID in "${IDS[@]}"; do
  echo "  $IID $(get "/intents/$IID" | jq -c '{status, sessions: (.sessionIds | length), deal: (.deal | {shopId, price: .price.amount}?), reason}')"
done
