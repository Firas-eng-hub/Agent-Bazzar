#!/usr/bin/env bash
# Demo reset (M6 step 16.2): put the stack in the known state the demo starts from, then print it.
#   scripts/demo-reset.sh            (k3s; MAIL_URL default http://localhost/mail)
# 1. remove leftover chaos experiments   2. wallets back to 5000 / 2000 TND   3. stock back to seed
# 4. empty the Mailpit inbox             5. print pods, Argo CD, the malicious seller switch, balances, stock, disk
set -euo pipefail
trap 'echo "FAILED at line $LINENO: $BASH_COMMAND" >&2' ERR
cd "$(dirname "$0")/.."
NS=${NAMESPACE:-agentbazaar}
MAIL=${MAIL_URL:-http://localhost/mail}

echo "== 1. chaos experiments left over"
kubectl delete podchaos,networkchaos,httpchaos -n "$NS" --all 2>&1 | sed 's/^/   /'
echo "== 2. wallets";  scripts/wallet-reset.sh | sed 's/^/   /'
echo "== 3. stock";    scripts/catalog-restock.sh | sed 's/^/   /'
echo "== 4. mailbox";  curl -sf -X DELETE "$MAIL/api/v1/messages" >/dev/null && echo "   Mailpit inbox emptied"

echo "== 5. state"
NOT_READY=$(kubectl get deploy -n "$NS" -o json \
  | jq -r '.items[] | select((.status.readyReplicas // 0) < .spec.replicas) | .metadata.name')
echo "   deployments not ready: ${NOT_READY:-none}"
echo "   buyer-agent pods: $(kubectl get pod -n "$NS" -l app=buyer-agent --no-headers | awk '{print $1" "$3}' | paste -sd, -)"
echo "   Argo CD: $(kubectl get app -n argocd agentbazaar -o jsonpath='{.status.sync.status} {.status.health.status}')"
for s in techzone medina premium; do
  echo "   seller-$s MALICIOUS=$(kubectl get cm -n "$NS" seller-$s-config -o jsonpath='{.data.MALICIOUS}')"
done
echo "   disk: $(df -h / | awk 'NR==2 {print $5 " used, " $4 " free"}')"
echo "   tip: leave ~5 min without purchases before the demo, so Groq's free-tier rate limit has recovered"
