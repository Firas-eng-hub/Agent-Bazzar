#!/usr/bin/env bash
# Chaos experiment 2 (M5 step 14.3): kill escrow-service between "the wallet locked the money" and "escrow saw it".
#   GATEWAY_URL=http://localhost/api chaos/kill-escrow-during-lock.sh [maxAmount] [minRamGb]
# 1. delay wallet -> escrow answers by 3 s (NetworkChaos)   2. buy with scripts/smoke.sh
# 3. when the lock transfer appears in the wallet ledger, SIGKILL escrow (PodChaos)
# 4. follow the saga to its end, then count the ledger transfers of that escrow (a double charge = 2 lock transfers)
set -euo pipefail
trap 'echo "FAILED at line $LINENO: $BASH_COMMAND" >&2' ERR
cd "$(dirname "$0")/.."
GW=${GATEWAY_URL:?set GATEWAY_URL, e.g. http://localhost/api}
NS=agentbazaar
LOG=$(mktemp)
ts() { date +%H:%M:%S.%N | cut -c1-12; }
sql() { kubectl exec -n $NS postgres-0 -- psql -U postgres -d walletdb -tAc "$1"; }   # read-only evidence
TOKEN=$(curl -sf --retry 3 --retry-all-errors -m 15 -X POST "$GW/auth/login" -H 'content-type: application/json' \
  -d '{"email":"buyer@agentbazaar.local","password":"'"${SEED_USER_PASSWORD:-demo1234}"'"}' | jq -r .accessToken)
get() { curl -sf "$GW$1" -H "Authorization: Bearer $TOKEN"; }

kubectl delete -f chaos/kill-escrow-during-lock.yaml -f chaos/escrow-lock-slow-answer.yaml --ignore-not-found >/dev/null
OLD_POD=$(kubectl get pod -n $NS -l app=escrow-service -o jsonpath='{.items[0].metadata.name}')
START=$(date -u +%Y-%m-%dT%H:%M:%S)
kubectl apply -f chaos/escrow-lock-slow-answer.yaml >/dev/null
kubectl wait networkchaos -n $NS escrow-lock-slow-answer --for=condition=AllInjected --timeout=60s >/dev/null
echo "$(ts) wallet -> escrow answers delayed 3 s; escrow pod: $OLD_POD"

scripts/smoke.sh "${1:-1500}" "${2:-8}" >"$LOG" 2>&1 &
SMOKE=$!
EID=""
for _ in $(seq 1 1200); do        # up to ~6 min: negotiation first, then the escrow starts
  EID=$(sql "select split_part(tx_id, ':', 1) from ledger_entries where tx_id like 'esc-%:lock'
             and created_at > '$START' limit 1")
  [ -n "$EID" ] && break
  kill -0 $SMOKE 2>/dev/null || break
  sleep 0.3
done
[ -n "$EID" ] || { cat "$LOG"; echo "no lock happened (no deal?)"; exit 1; }
kubectl apply -f chaos/kill-escrow-during-lock.yaml >/dev/null
KILLED=$(date +%s.%N)
echo "$(ts) lock transfer of $EID is in the ledger, escrow has not seen the answer: SIGKILL escrow"

NEW_POD=""
until [ -n "$NEW_POD" ]; do
  sleep 0.5
  NEW_POD=$(kubectl get pod -n $NS -l app=escrow-service -o name | sed 's|pod/||' | grep -vx "$OLD_POD" || true)
done
kubectl wait pod -n $NS "$NEW_POD" --for=condition=Ready --timeout=180s >/dev/null
echo "$(ts) new escrow pod $NEW_POD Ready after $(echo "$(date +%s.%N) - $KILLED" | bc | cut -c1-5) s"

wait $SMOKE || true
for _ in $(seq 1 180); do
  E=$(get "/escrows/$EID" 2>/dev/null || echo '{}')
  case $(echo "$E" | jq -r .status) in COMPLETED|REFUNDED|FAILED) break ;; esac
  sleep 1
done
kubectl delete -f chaos/escrow-lock-slow-answer.yaml --ignore-not-found >/dev/null
echo "$(ts) escrow: $(echo "$E" | jq -c '{status, done, failedStep, reason}')"
echo "----- smoke.sh -----"; grep -E "^(balance|intent|  =>|---)" "$LOG" || true
echo "balance now: $(get /wallet | jq -r .balance.amount) TND"
echo "----- wallet ledger for $EID -----"
sql "select tx_id, account_id, amount, to_char(created_at, 'HH24:MI:SS.MS') from ledger_entries
     where tx_id like '$EID:%' order by id"
echo "lock transfers: $(sql "select count(distinct id) / 2 from ledger_entries where tx_id = '$EID:lock'")"
echo "----- escrow-service log, new pod -----"
kubectl logs -n $NS "$NEW_POD" -c app | grep -E "$EID|Orchestrat" | grep -vE "GET /escrows" | tail -10 || true
echo "----- wallet-service: lock requests since the start (one per attempt) -----"
kubectl logs -n $NS deploy/wallet-service -c app --timestamps --since-time="${START}Z" | grep "POST /escrow/" || true
