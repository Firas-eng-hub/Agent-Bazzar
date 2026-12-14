#!/usr/bin/env bash
# Demo reset: top the demo buyers back up to their welcome balance (u42 5000 TND, u7 2000 TND).
# Append-only: adds transfers from system:mint, never deletes ledger rows (BR-19).
#   scripts/wallet-reset.sh            (k3s; namespace from NAMESPACE, default agentbazaar)
set -euo pipefail
NS=${NAMESPACE:-agentbazaar}
kubectl -n "$NS" exec deploy/wallet-service -c app -- python -m app.adapters.topup
