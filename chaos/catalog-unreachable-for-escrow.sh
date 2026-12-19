#!/usr/bin/env bash
# Chaos experiment 4 (M5 step 14.5): catalog-service unreachable for escrow right after the money is locked.
#   GATEWAY_URL=http://localhost/api chaos/catalog-unreachable-for-escrow.sh [maxAmount] [minRamGb]
# 1. drop catalog -> escrow packets (NetworkChaos)   2. buy with scripts/smoke.sh (LOCK works, RESERVE cannot)
# 3. as soon as the compensation asks catalog to release the reservation, end the fault (MAX_SECONDS fallback)
# 4. follow the saga to its end; print the money (wallet ledger), the reservation and the stock (catalog DB)
set -euo pipefail
trap 'echo "FAILED at line $LINENO: $BASH_COMMAND" >&2' ERR
cd "$(dirname "$0")/.."
GW=${GATEWAY_URL:?set GATEWAY_URL, e.g. http://localhost/api}
NS=agentbazaar
MAX=${MAX_SECONDS:-120}
LOG=$(mktemp)
ts() { date +%H:%M:%S.%N | cut -c1-12; }
sql() { kubectl exec -n $NS postgres-0 -- psql -U postgres -d "$1" -tAc "$2"; }   # read-only evidence
TOKEN=$(curl -sf --retry 3 --retry-all-errors -m 15 -X POST "$GW/auth/login" -H 'content-type: application/json' \
  -d '{"email":"buyer@agentbazaar.local","password":"'"${SEED_USER_PASSWORD:-demo1234}"'"}' | jq -r .accessToken)
get() { curl -sf "$GW$1" -H "Authorization: Bearer $TOKEN"; }
stock() { sql catalogdb "select string_agg(id || '=' || stock, ' ' order by id) from listings where category = 'laptops'"; }

kubectl delete -f chaos/catalog-unreachable-for-escrow.yaml --ignore-not-found >/dev/null
ESC_POD=$(kubectl get pod -n $NS -l app=escrow-service -o jsonpath='{.items[0].metadata.name}')
START=$(date -u +%Y-%m-%dT%H:%M:%S)
echo "$(ts) stock before: $(stock)"
kubectl apply -f chaos/catalog-unreachable-for-escrow.yaml >/dev/null
kubectl wait networkchaos -n $NS catalog-unreachable-for-escrow --for=condition=AllInjected --timeout=60s >/dev/null
echo "$(ts) catalog -> escrow packets dropped (100 %)"

scripts/smoke.sh "${1:-1500}" "${2:-8}" >"$LOG" 2>&1 &
SMOKE=$!
EID=""
for _ in $(seq 1 1200); do        # negotiation first, then the buyer agent starts the escrow
  EID=$(grep -o '"escrowId":"esc-[^"]*"' "$LOG" | cut -d'"' -f4 || true)
  [ -n "$EID" ] && break
  kill -0 $SMOKE 2>/dev/null || break
  sleep 0.3
done
[ -n "$EID" ] || { cat "$LOG"; echo "no escrow started (no deal?)"; exit 1; }
SAGA=$(date +%s)
echo "$(ts) saga $EID started"
for _ in $(seq 1 "$MAX"); do      # compensation has started when catalog gets the release request
  kubectl logs -n $NS deploy/catalog-service -c app --since-time="${START}Z" | grep -q "/internal/reservations/$EID/release" && break
  sleep 1
done
echo "$(ts) reservation release requested after $(( $(date +%s) - SAGA )) s (compensation running): catalog reachable again"
kubectl delete -f chaos/catalog-unreachable-for-escrow.yaml --ignore-not-found >/dev/null

for _ in $(seq 1 300); do
  E=$(get "/escrows/$EID" 2>/dev/null || echo '{}')
  case $(echo "$E" | jq -r .status) in COMPLETED|REFUNDED|FAILED) break ;; esac
  sleep 1
done
wait $SMOKE || true
echo "$(ts) escrow ended after $(( $(date +%s) - SAGA )) s: $(echo "$E" | jq -c '{status, done, failedStep, reason}')"
echo "----- smoke.sh -----"; grep -E "^(balance before|intent|  =>)" "$LOG" || true
echo "balance now: $(get /wallet | jq -r .balance.amount) TND"
echo "----- wallet ledger for $EID -----"
sql walletdb "select tx_id, account_id, amount, to_char(created_at, 'HH24:MI:SS.MS') from ledger_entries
              where tx_id like '$EID:%' order by id"
echo "----- catalog: reservation of $EID, stock -----"
sql catalogdb "select escrow_id, listing_id, state from reservations where escrow_id = '$EID'" || true
echo "stock after: $(stock)"
echo "----- escrow sidecar (daprd): retries and circuit breaker -----"
kubectl logs -n $NS "$ESC_POD" -c daprd --since-time="${START}Z" \
  | grep -E "circuit|Circuit|Retrying|completed with" | sed -E 's/ app_id=.*//' | cut -c1-200 | tail -20 || true
echo "----- catalog-service: reservation requests that reached the app -----"
kubectl logs -n $NS deploy/catalog-service -c app --timestamps --since-time="${START}Z" | grep "/internal/reservations" || true
