#!/usr/bin/env bash
# Step 6c evidence: which Dapr components each sidecar has loaded (from its metadata API, localhost:3500/v1.0/metadata).
# Usage: scripts/scopes-check.sh   (needs kubectl access to namespace agentbazaar)
set -euo pipefail
NS=${NS:-agentbazaar}
APPS="gateway wallet-service catalog-service guardrail-service negotiation-service buyer-agent escrow-service seller-techzone seller-medina seller-premium"

printf '%-20s %-7s %-11s %-4s %-5s\n' app pubsub statestore llm smtp
for app in $APPS; do
  kubectl exec -n "$NS" "deploy/$app" -c app -- python -c "
import json, urllib.request as u
names = {c['name'] for c in json.load(u.urlopen('http://localhost:3500/v1.0/metadata', timeout=10)).get('components', [])}
print('$app', *[('yes' if n in names else '-') for n in ('pubsub', 'statestore', 'llm', 'smtp')])
" | { read -r a p s l m; printf '%-20s %-7s %-11s %-4s %-5s\n' "$a" "$p" "$s" "$l" "$m"; }
done
