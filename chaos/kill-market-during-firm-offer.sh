#!/usr/bin/env bash
# Chaos experiment 5 (step 17.4): kill the pod that hosts the market while a firm offer is active.
#   GATEWAY_URL=http://localhost/api chaos/kill-market-during-firm-offer.sh [maxAmount] [minRamGb]
# 1. start a strategic purchase   2. find the pod hosting its StrategicMarket actor   3. watch the actor from the
# OTHER pod   4. when the shop renews its offer, SIGKILL the host   5. compare the offer, then check that the
# purchase has one winner and one payment.   WATCH_SHOP (default medina) = the shop whose offer is compared.
set -euo pipefail
trap 'echo "FAILED at line $LINENO: $BASH_COMMAND" >&2' ERR
cd "$(dirname "$0")/.."
: "${GATEWAY_URL:?set GATEWAY_URL, e.g. http://localhost/api}"
NS=agentbazaar
SHOP=${WATCH_SHOP:-medina}
LOG=$(mktemp); WATCH=$(mktemp)
ts() { date +%H:%M:%S.%N | cut -c1-10; }
pods() { kubectl get pod -n $NS -l app=negotiation-service --no-headers | awk '$2=="2/2" && $3=="Running" {print $1}'; }
sql() { kubectl exec -n $NS postgres-0 -- psql -U postgres -d walletdb -tAc "$1"; }   # read-only evidence

kubectl delete podchaos -n $NS kill-market-during-firm-offer --ignore-not-found >/dev/null
[ "$(pods | wc -l)" -ge 2 ] || { echo "needs 2 Ready negotiation-service pods"; exit 1; }

SMOKE_MODE=strategic scripts/smoke.sh "${1:-1500}" "${2:-16}" >"$LOG" 2>&1 &
SMOKE=$!
HOST=""
for _ in $(seq 1 120); do
  IID=$(grep -oE 'int-[0-9a-f]+' "$LOG" | head -1 || true)
  if [ -n "$IID" ]; then
    for p in $(pods); do
      if kubectl logs -n $NS "$p" -c app --since=2m | grep "market $IID opened" >/dev/null; then HOST=$p; fi
    done
  fi
  [ -n "$HOST" ] && break
  sleep 0.5
done
[ -n "$HOST" ] || { cat "$LOG"; echo "no market was opened"; exit 1; }
OTHER=$(pods | grep -vx "$HOST" | head -1)
echo "$(ts) market $IID is hosted by $HOST; watching it from $OTHER"

kubectl exec -i -n $NS "$OTHER" -c app -- python -u - watch "$IID" "neg-${IID#int-}-$SHOP" <chaos/market_watch.py >"$WATCH" &
WATCHER=$!
round() { grep -oE '"round": [0-9]+' "$WATCH" | tail -1 | grep -oE '[0-9]+' || true; }
until [ -n "$(round)" ]; do kill -0 $WATCHER 2>/dev/null || { echo "no offer from $SHOP"; exit 1; }; sleep 0.2; done
FIRST=$(round)
while [ "$(round)" = "$FIRST" ]; do kill -0 $WATCHER 2>/dev/null || { echo "market closed too early"; exit 1; }; sleep 0.1; done

# the offer was renewed a moment ago: almost 30 s left
sed "s/POD_NAME/$HOST/" chaos/kill-market-during-firm-offer.yaml | kubectl apply -f - >/dev/null
while kubectl get pod -n $NS "$HOST" >/dev/null 2>&1; do sleep 0.1; done
KILLED=$(date +%s.%N)
echo "$(ts) $HOST is gone (SIGKILL) while the offer of $SHOP is active"

wait $WATCHER || true
wait $SMOKE || true
RESULT=0
echo "----- the firm offer of $SHOP, as the actor answers -----"
python3 chaos/market_watch.py report "$WATCH" "$KILLED" || RESULT=1
echo "----- the purchase -----"; grep -E "^(balance|intent|escrow|  =>|---)" "$LOG" || true
for p in $(pods); do kubectl logs -n $NS "$p" -c app --since=10m | grep -E "market $IID (closed|refused)" | sed "s/^/$p: /" || true; done
EID=$(grep -oE 'esc-[0-9a-f]+' "$LOG" | head -1 || true)
echo "negotiations that ended AGREED: $(grep -c '=> AGREED' "$LOG" || true)"
if [ -n "$EID" ]; then
  echo "lock transfers for $EID: $(sql "select count(distinct id) / 2 from ledger_entries where tx_id = '$EID:lock'")"
fi
kubectl delete podchaos -n $NS kill-market-during-firm-offer --ignore-not-found >/dev/null
echo "raw answers: $WATCH"
exit $RESULT
