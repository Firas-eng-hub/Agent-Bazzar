# ADR 0007: Run two buyer-agent replicas, so a crash does not lose the live negotiations

- **Status:** accepted (2026-12-19, after chaos experiment 1 was run twice, M5 step 14.2 / 14.2b)
- **Date:** 2026-12-19
- **Changes:** ARCHITECTURE §3 (buyer-agent ran as 1 pod), §9.6, §10

## Context
The buyer agent runs every purchase as a Dapr Workflow (TR-7), so a crash cannot lose or corrupt a purchase: the
workflow is replayed from its history. But the buyer agent is also a **live party in a timed protocol**: the
negotiation actor calls it for every buyer turn, and BR-8 closes a session when a party stays silent for its turn
time (30 s, `turn_timeout_seconds`).

Chaos experiment 1 (`chaos/kill-buyer-mid-negotiation.yaml`, SIGKILL of the buyer pod mid-negotiation) measured it
with one replica: the replacement pod was Ready after **55.6 s** (~10 s pod sandbox, ~40 s Python + dapr-agents +
sidecar start, readiness checked every 10 s). Both negotiations ended `FAILED: buyer turn timed out`, the intent ended
`NO_DEAL`. The workflow itself survived and ended cleanly, and no money moved, but the purchase was lost.

## Decision
- `buyer-agent` runs **2 replicas** (`values.yaml: buyer-agent.replicas: 2`; the chart template now reads an
  optional `replicas` per service, default 1; autoscaled services still leave it to KEDA).
- No code change: Dapr service invocation sends each turn to a live replica, and the placement service moves the
  dead pod's workflow actors to the surviving pod. Pub/sub delivers each event to one replica (one consumer group
  per app id), and the `intent.created` handler was already idempotent.

Re-running the same experiment with 2 replicas: **0 failed turns** (the next turn, 0.8 s after the kill, was
answered by the other pod), the workflow moved to the surviving pod, deal at 1003 TND, escrow COMPLETED, buyer
charged once.

## Alternatives considered
- **Raise the turn time to ~90 s:** changes BR-8, and a really silent or stuck agent then takes 3× longer to lose
  for every user. Also still fragile: one slow restart (image pull, busy node) and the timeout is exceeded again.
- **Pause the turn clock while the agent is unreachable:** code in the negotiation engine, and "the pod crashed"
  and "the agent never answers" become the same thing, so a broken agent could stall a session forever.
- **Make the pod start faster:** worth doing, but ~40 s is mostly Python imports and sidecar start; even at 20 s
  there is no margin under 30 s once the probe period is added.
- **Autoscale buyer-agent with KEDA:** ADR 0006 already found no clean demand signal for it; the need here is
  availability (never 0 live pods), not throughput.

## Consequences
- `+` A crash or a node-level kill of one buyer pod is invisible to the purchase (measured).
- `+` Deploys too: with `maxSurge: 0, maxUnavailable: 1`, one replica keeps serving while the other is replaced.
- `−` One more pod: ~260 MB for the app + its sidecar (4.7 Gi was free).
- `−` Logs of one purchase are spread over 2 pods (the workflow may run on either); traces in Jaeger are the way
  to follow one purchase.
- Open: the other single-replica services on the timed path (negotiation-service, the sellers at 1 replica) have
  the same weakness; they can be measured the same way with a PodChaos.
