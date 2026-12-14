#!/usr/bin/env bash
# Lint + every test suite + web type-check. Run from anywhere: scripts/test-all.sh
set -euo pipefail
cd "$(dirname "$0")/.."
UV=${UV:-uv}

echo "== ruff (lint + format check)"
$UV run ruff check .
$UV run ruff format --check .

fail=0
for dir in libs/common services/*/; do
  [ -f "$dir/pyproject.toml" ] || continue          # skips services/web (npm)
  printf "== pytest %-32s " "$dir"
  if out=$(cd "$dir" && $UV run pytest -q -p no:warnings 2>&1); then
    echo "$out" | tail -1
  else
    echo "FAILED"; echo "$out" | tail -30; fail=1
  fi
done

for svc in wallet-service escrow-service; do
  echo "== mypy --strict ($svc)"
  (cd services/$svc && $UV run mypy app)
done

echo "== agent eval gate"
if ev=$($UV run python -m evals.run); then echo "$ev" | sed -n 1,2p; else echo "$ev"; fail=1; fi

if [ -d services/web/node_modules ]; then
  echo "== tsc (web)"
  (cd services/web && npx tsc -b && echo ok)
fi
exit $fail
