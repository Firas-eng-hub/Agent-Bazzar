#!/usr/bin/env bash
# Step 6a evidence: call wallet-service through each caller's own Dapr sidecar and print the HTTP status.
# "dapr-acl" = denied by the sidecar policy (wallet-service-config); "app" = the call reached wallet-service.
# Usage: scripts/acl-check.sh   (needs kubectl access to namespace agentbazaar)
set -euo pipefail
NS=${NS:-agentbazaar}

call() {  # caller verb path expected
  local caller=$1 verb=$2 path=$3 expected=$4
  local code by
  read -r code by < <(kubectl exec -n "$NS" "deploy/$caller" -c app -- python -c "
import urllib.request as u, urllib.error as e
data = b'{}' if '$verb' == 'POST' else None
req = u.Request('http://localhost:3500/v1.0/invoke/wallet-service/method/$path', data=data,
                method='$verb', headers={'Content-Type': 'application/json'})
try: print(u.urlopen(req, timeout=10).status, 'app')
except e.HTTPError as err:
    body = err.read().decode(errors='replace').lower()
    print(err.code, 'dapr-acl' if 'access control' in body or 'permission' in body else 'app')
")
  local verdict=OK; [[ "$expected" == "403" && "$code" != "403" ]] && verdict=FAIL
  [[ "$expected" != "403" && "$code" == "403" ]] && verdict=FAIL
  printf '%-18s %-5s %-22s -> %s by %-8s (expected %s) %s\n' "$caller" "$verb" "/$path" "$code" "$by" "$expected" "$verdict"
}

echo "caller             verb  path                      result"
call escrow-service    POST escrow/lock          422   # allowed; empty body rejected by the app, no money moves
call escrow-service    GET  users/u42            200
call gateway           GET  wallets/u42          200
call guardrail-service GET  mandates/public-key  200
call gateway           POST escrow/lock          403   # gateway may not move money
call buyer-agent       POST escrow/release       403   # an agent may not move money
call seller-techzone   POST escrow/release       403   # a seller may not pay itself
call buyer-agent       GET  wallets/u42          403   # not in the allow-list at all
call guardrail-service GET  wallets/u42          403   # listed, but only for the public key
