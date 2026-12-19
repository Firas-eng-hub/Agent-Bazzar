#!/usr/bin/env bash
# Chaos experiment 3 (M5 step 14.4): the wallet answers escrow 6 s late (above the 5 s timeout).
#   GATEWAY_URL=http://localhost/api chaos/wallet-slow-for-escrow.sh [maxAmount] [minRamGb]
#   SLOW_SECONDS=60 (default): how long the wallet stays slow once the saga has started
# 1. delay wallet -> escrow answers by 6 s (NetworkChaos)   2. buy with scripts/smoke.sh
# 3. SLOW_SECONDS after the saga starts, remove the delay   4. follow the saga to its end
# 5. print the money (ledger), the escrow sidecar's circuit-breaker log lines and the wallet's lock requests
set -euo pipefail
trap 'echo "FAILED at line $LINENO: $BASH_COMMAND" >&2' ERR
cd "$(dirname "$0")/.."
GW=${GATEWAY_URL:?set GATEWAY_URL, e.g. http://localhost/api}
NS=agentbazaar
SLOW=${SLOW_SECONDS:-60}
LOG=$(mktemp)
ts() { date +%H:%M:%S.%N | cut -c1-12; }
sql() { kubectl exec -n $NS postgres-0 -- psql -U postgres -d walletdb -tAc "$1"; }   # read-only evidence
TOKEN=$(curl -sf --retry 3 --retry-all-errors -m 15 -X POST "$GW/auth/login" -H 'content-type: application/json' \
  -d '{"email":"buyer@agentbazaar.local","password":"'"${SEED_USER_PASSWORD:-demo1234}"'"}' | jq -r .accessToken)
get() { curl -sf "$GW$1" -H "Authorization: Bearer $TOKEN"; }

kubectl delete -f chaos/wallet-slow-for-escrow.yaml --ignore-not-found >/dev/null
ESC_POD=$(kubectl get pod -n $NS -l app=escrow-service -o jsonpath='{.items[0].metadata.name}')
START=$(date -u +%Y-%m-%dT%H:%M:%S)
kubectl apply -f chaos/wallet-slow-for-escrow.yaml >/dev/null
kubectl wait networkchaos -n $NS wallet-slow-for-escrow --for=condition=AllInjected --timeout=60s >/dev/null
echo "$(ts) wallet -> escrow answers delayed 6 s (resiliency timeout: 5 s); escrow pod: $ESC_POD"

scripts/smoke.sh "${1:-1500}" "${2:-8}" >"$LOG" 2>&1 &
SMOKE=$!
EID=""
for _ in $(seq 1 1200); do        # the negotiation first (~1-3 min), then the buyer agent starts the escrow
  EID=$(grep -o '"escrowId":"esc-[^"]*"' "$LOG" | cut -d'"' -f4 || true)
  [ -n "$EID" ] && break
  kill -0 $SMOKE 2>/dev/null || break
  sleep 0.3
done
[ -n "$EID" ] || { cat "$LOG"; echo "no escrow started (no deal?)"; exit 1; }
SAGA=$(date +%s)
echo "$(ts) saga $EID started; the wallet stays slow for $SLOW s"
for _ in $(seq 1 "$SLOW"); do
  sleep 1
  case $(get "/escrows/$EID" 2>/dev/null | jq -r .status) in COMPLETED|REFUNDED|FAILED) break ;; esac
done
kubectl delete -f chaos/wallet-slow-for-escrow.yaml --ignore-not-found >/dev/null
echo "$(ts) delay removed after $(( $(date +%s) - SAGA )) s; escrow so far: $(get "/escrows/$EID" | jq -c '{status, done}')"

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
sql "select tx_id, account_id, amount, to_char(created_at, 'HH24:MI:SS.MS') from ledger_entries
     where tx_id like '$EID:%' order by id"
echo "----- escrow sidecar (daprd): circuit breaker and timeouts -----"
kubectl logs -n $NS "$ESC_POD" -c daprd --since-time="${START}Z" \
  | grep -iE "circuit|breaker|deadline|timeout" | cut -c1-220 | tail -20 || true
echo "----- wallet-service: escrow requests that reached the app -----"
kubectl logs -n $NS deploy/wallet-service -c app --timestamps --since-time="${START}Z" | grep "POST /escrow/" || true
