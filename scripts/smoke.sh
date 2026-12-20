#!/usr/bin/env bash
# End-to-end check against a running stack (scripts/dev-up.sh): log in, create an intent,
# approve its mandate, let the buyer agent negotiate with every matching shop in parallel,
# then follow the escrow saga to its end.
#   scripts/smoke.sh [maxAmount] [minRamGb]     e.g. scripts/smoke.sh 1500 16
#   SMOKE_MODE=strategic scripts/smoke.sh 1500 16   (the shops compete in one market, ADR 0009)
#   SMOKE_EMAIL=buyer2@agentbazaar.local scripts/smoke.sh   (second demo buyer, 2000 TND)
set -euo pipefail
GW=${GATEWAY_URL:-http://localhost:8000}
MAX=${1:-1500}
RAM=${2:-16}
PASSWORD=${SEED_USER_PASSWORD:-demo1234}
MODE=${SMOKE_MODE:-standard}
EMAIL=${SMOKE_EMAIL:-buyer@agentbazaar.local}

TOKEN=$(curl -sf -X POST "$GW/auth/login" -H 'content-type: application/json' \
  -d "{\"email\":\"$EMAIL\",\"password\":\"$PASSWORD\"}" | jq -r .accessToken)
AUTH="Authorization: Bearer $TOKEN"
get() { curl -sf "$GW$1" -H "$AUTH"; }
echo "balance before: $(get /wallet | jq -r .balance.amount) TND"

DRAFT=$(curl -sf -X POST "$GW/intents" -H "$AUTH" -H 'content-type: application/json' \
  -d "{\"category\":\"laptops\",\"maxAmount\":\"$MAX\",\"minRamGb\":$RAM}")
IID=$(echo "$DRAFT" | jq -r .mandate.intentId)
echo "intent $IID: mandate $(echo "$DRAFT" | jq -c '.mandate | {maxAmount, category, constraints, status: "'"$(echo "$DRAFT" | jq -r .status)"'"}')"
curl -sf -X POST "$GW/intents/$IID/approve" -H "$AUTH" -H 'content-type: application/json' \
  -d "{\"mode\":\"$MODE\"}" >/dev/null
echo "approved (mandate signed, $MODE mode); buyer agent starting"

STATUS=""
for _ in $(seq 1 240); do
  sleep 1
  I=$(get "/intents/$IID" 2>/dev/null || echo '{}')
  STATUS=$(echo "$I" | jq -r '.status // "STARTING"')
  case $STATUS in DECIDED|NO_DEAL) break ;; esac
done
for SID in $(echo "$I" | jq -r '.sessionIds[]?'); do
  S=$(get "/negotiations/$SID")
  echo "--- $SID: $(echo "$S" | jq -r '"\(.listingTitle) (list \(.listPrice.amount))"')"
  echo "$S" | jq -r '.messages[] | "  r\(.round) \(.from) \(.type) \(.price.amount // "")"'
  echo "$S" | jq -r '"  => \(.status) \(.agreedPrice.amount // "") \(.reason // "")"'
done
echo "intent: $STATUS $(echo "$I" | jq -c '{deal: .deal | {shopId, price: .price.amount}?, escrowId, reason}')"

EID=$(echo "$I" | jq -r '.escrowId // empty')
if [ -n "$EID" ]; then
  for _ in $(seq 1 60); do
    sleep 1
    E=$(get "/escrows/$EID" 2>/dev/null || echo '{}')
    case $(echo "$E" | jq -r .status) in COMPLETED|REFUNDED|FAILED) break ;; esac
  done
  echo "escrow: $(echo "$E" | jq -c '{status, done, failedStep, reason}')"
fi
echo "balance after: $(get /wallet | jq -r .balance.amount) TND"
[ "$STATUS" = DECIDED ] || [ "$STATUS" = NO_DEAL ]
