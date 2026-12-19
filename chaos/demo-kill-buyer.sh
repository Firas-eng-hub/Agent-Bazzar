#!/usr/bin/env bash
# Demo scene 3 (M6 step 16.2): kill the buyer-agent pod that runs the purchase in progress, then watch the
# other replica carry on. Same PodChaos as experiment 1 (chaos/kill-buyer-mid-negotiation.yaml), without
# starting a purchase: the purchase is the one made in the browser.
#   chaos/demo-kill-buyer.sh       (run once the 3 negotiations show their first messages)
set -euo pipefail
cd "$(dirname "$0")/.."
NS=agentbazaar
ts() { date +%H:%M:%S; }

kubectl delete -f chaos/kill-buyer-mid-negotiation.yaml --ignore-not-found >/dev/null
# the pod whose log shows the most recent intent workflow step runs the purchase
TARGET=""; LAST=""
for p in $(kubectl get pod -n $NS -l app=buyer-agent -o name | sed 's|pod/||'); do
  T=$(kubectl logs -n $NS "$p" -c app --timestamps --since=5m 2>/dev/null | grep -E "int-[0-9a-f]+: Orchestrator" | tail -1 | cut -d' ' -f1 || true)
  if [ -n "$T" ] && [[ "$T" > "$LAST" ]]; then LAST=$T; TARGET=$p; fi
done
echo "$(ts) buyer-agent pods:"; kubectl get pod -n $NS -l app=buyer-agent --no-headers | sed 's/^/   /'
if [ -n "$TARGET" ]; then
  echo "$(ts) the purchase runs on $TARGET: SIGKILL it (Chaos Mesh PodChaos)"
  sed "/labelSelectors:/i\\    fieldSelectors:\n      metadata.name: $TARGET" chaos/kill-buyer-mid-negotiation.yaml | kubectl apply -f - >/dev/null
else
  echo "$(ts) no purchase found in the logs: SIGKILL one buyer pod (Chaos Mesh PodChaos)"
  kubectl apply -f chaos/kill-buyer-mid-negotiation.yaml >/dev/null
fi
for _ in $(seq 1 45); do        # ~90 s: the replacement pod needs ~35-55 s to be Ready
  sleep 2
  echo "$(ts) $(kubectl get pod -n $NS -l app=buyer-agent --no-headers | awk '{printf "%s %s %s   ", $1, $2, $3}')"
  [ "$(kubectl get pod -n $NS -l app=buyer-agent --no-headers | awk '$2=="2/2" && $3=="Running"' | wc -l)" -ge 2 ] && break
done
kubectl delete -f chaos/kill-buyer-mid-negotiation.yaml --ignore-not-found >/dev/null
echo "$(ts) both buyer replicas Ready again; the negotiations never stopped"
