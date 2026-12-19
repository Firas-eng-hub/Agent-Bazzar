#!/usr/bin/env bash
# Chaos experiment 1 (M5 step 14.2): kill buyer-agent while its negotiations are running.
#   GATEWAY_URL=http://localhost/api chaos/kill-buyer-mid-negotiation.sh [maxAmount] [minRamGb]
# Starts a purchase with scripts/smoke.sh, waits until a session has at least MIN_MSGS messages,
# applies the PodChaos, measures the outage, then shows how the intent, the sessions and the escrow ended.
set -euo pipefail
trap 'echo "FAILED at line $LINENO: $BASH_COMMAND" >&2' ERR
cd "$(dirname "$0")/.."
GW=${GATEWAY_URL:?set GATEWAY_URL, e.g. http://localhost/api}
MAX=${1:-1500}
RAM=${2:-8}
MIN_MSGS=${MIN_MSGS:-2}            # kill after the buyer's offer and the seller's first answer
NS=agentbazaar
LOG=$(mktemp)
ts() { date +%H:%M:%S.%N | cut -c1-12; }

TOKEN=$(curl -sf --retry 3 --retry-all-errors -m 15 -X POST "$GW/auth/login" -H 'content-type: application/json' \
  -d '{"email":"buyer@agentbazaar.local","password":"'"${SEED_USER_PASSWORD:-demo1234}"'"}' | jq -r .accessToken)
get() { curl -sf "$GW$1" -H "Authorization: Bearer $TOKEN"; }

kubectl delete -f chaos/kill-buyer-mid-negotiation.yaml --ignore-not-found >/dev/null
OLD_PODS=$(kubectl get pod -n $NS -l app=buyer-agent -o name | sed 's|pod/||')
echo "$(ts) buyer pods before: $(echo $OLD_PODS)"

scripts/smoke.sh "$MAX" "$RAM" >"$LOG" 2>&1 &
SMOKE=$!
IID=""
for _ in $(seq 1 60); do
  sleep 1
  IID=$(sed -n 's/^intent \([^:]*\): mandate.*/\1/p' "$LOG")
  [ -n "$IID" ] && break
done
[ -n "$IID" ] || { cat "$LOG"; echo "no intent id"; exit 1; }
echo "$(ts) intent $IID approved"

for _ in $(seq 1 180); do
  sleep 1
  N=0
  for SID in $(get "/intents/$IID" | jq -r '.sessionIds[]?'); do
    M=$(get "/negotiations/$SID" | jq '.messages | length')
    [ "$M" -gt "$N" ] && N=$M
  done
  [ "$N" -ge "$MIN_MSGS" ] && break
done
# With several replicas, kill the pod that runs this intent's workflow (its log names the instance id)
TARGET=""
for P in $OLD_PODS; do
  kubectl logs -n $NS "$P" -c app | grep -q "$IID: Orchestrator" && TARGET=$P
done
echo "$(ts) a session has $N messages: killing ${TARGET:-one buyer pod} (SIGKILL)"
if [ -n "$TARGET" ]; then         # same experiment, narrowed to that pod by name
  sed "s|^      app: buyer-agent$|&\n    fieldSelectors:\n      metadata.name: $TARGET|" chaos/kill-buyer-mid-negotiation.yaml \
    | kubectl apply -f - >/dev/null
else
  kubectl apply -f chaos/kill-buyer-mid-negotiation.yaml >/dev/null
fi
KILLED=$(date +%s.%N)
sleep 1
echo "$(ts) killed: $(kubectl get podchaos -n $NS kill-buyer-mid-negotiation -o jsonpath='{.status.experiment.containerRecords[*].id}')"

NEW_POD=""
until [ -n "$NEW_POD" ]; do           # the ReplicaSet creates a replacement with a new name
  sleep 0.5
  NEW_POD=$(kubectl get pod -n $NS -l app=buyer-agent -o name | sed 's|pod/||' | grep -vxF "$OLD_PODS" || true)
done
kubectl wait pod -n $NS "$NEW_POD" --for=condition=Ready --timeout=180s >/dev/null
echo "$(ts) new buyer pod $NEW_POD Ready after $(echo "$(date +%s.%N) - $KILLED" | bc | cut -c1-5) s"

wait $SMOKE && RC=0 || RC=$?
echo "----- smoke.sh (exit $RC) -----"
cat "$LOG"
for P in $(kubectl get pod -n $NS -l app=buyer-agent -o name | sed 's|pod/||'); do
  echo "----- buyer-agent log, $P (this intent) -----"
  kubectl logs -n $NS "$P" -c app | grep "$IID" | grep -v "GET /health" | tail -8 || true
done
kubectl get podchaos -n $NS kill-buyer-mid-negotiation -o jsonpath='{.status.experiment.containerRecords[*].events[*]}{"\n"}'
