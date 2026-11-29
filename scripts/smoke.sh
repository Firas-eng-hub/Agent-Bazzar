#!/usr/bin/env bash
# End-to-end check against a running stack (dapr run -f .): log in, start one negotiation
# through the gateway, wait for the end, print the transcript.
#   scripts/smoke.sh [listingId] [maxAmount]     e.g. scripts/smoke.sh md-840g8 1500
set -euo pipefail
GW=${GATEWAY_URL:-http://localhost:8000}
LISTING=${1:-tz-t14}
MAX=${2:-1500}
PASSWORD=${SEED_USER_PASSWORD:-demo1234}

TOKEN=$(curl -sf -X POST "$GW/auth/login" -H 'content-type: application/json' \
  -d "{\"email\":\"buyer@agentbazaar.local\",\"password\":\"$PASSWORD\"}" | jq -r .accessToken)
AUTH="Authorization: Bearer $TOKEN"

SID=$(curl -sf -X POST "$GW/negotiations" -H "$AUTH" -H 'content-type: application/json' \
  -d "{\"listingId\":\"$LISTING\",\"maxAmount\":\"$MAX\"}" | jq -r .sessionId)
echo "session $SID: $LISTING, mandate max $MAX TND"

for _ in $(seq 1 90); do
  sleep 1
  S=$(curl -sf "$GW/negotiations/$SID" -H "$AUTH")
  STATUS=$(echo "$S" | jq -r .status)
  case $STATUS in AGREED|FAILED|BLOCKED) break ;; esac
done

echo "$S" | jq -r '.messages[] | "  r\(.round) \(.from) \(.type) \(.price.amount // "") | \(.text)"'
echo "$S" | jq -r '"=> \(.status) \(.agreedPrice.amount // "") \(.reason // "")"'
[ "$STATUS" = AGREED ] || [ "$STATUS" = FAILED ] || [ "$STATUS" = BLOCKED ]
