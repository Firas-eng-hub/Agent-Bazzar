# ADR 0009: Add a Strategic negotiation mode with one market actor per purchase

- **Status:** accepted (2026-12-20); built and deployed with two negotiation-service replicas
- **Date:** 2026-12-20
- **Changes:** ARCHITECTURE §5; design in [strategic-negotiation.md](../strategic-negotiation.md)

## Context
The three negotiations of a purchase are independent: prices follow fixed tables per round and are compared only at
the end. The scenario therefore shows little of why the project coordinates its agents with Dapr.

## Decision
- Add a **Strategic** mode, chosen per purchase. **Standard** (today's behaviour) stays the default.
- One `StrategicMarket` Dapr actor per purchase, in `negotiation-service`, holds the firm offers and their deadlines
  and allows one winner. A negotiation must claim the win before it becomes `AGREED`.
- Prices stay deterministic and use a Nash bargaining target with an estimated floor. Real floors stay secret.
- `negotiation-service` will run 2 replicas, so that an actor can move before a 30 s firm offer expires.

## Alternatives considered
- **Replace the current mode:** breaks the finished demo and removes the baseline for comparison.
- **A new microservice for the market:** one more deployment on a small VM; `negotiation-service` already hosts actors.
- **Keep the best offer in the buyer workflow:** possible, but every offer would become a workflow event and the
  single-winner check would be further from the negotiations.
- **Redis or PostgreSQL with our own locks and timers:** possible, but we would write and test what actors provide.

## Consequences
- `+` Offers influence each other, and the two modes can be compared on the same scenarios.
- `+` No change to the wallet or the escrow saga.
- `−` Two modes to test, and one more pod with its sidecar.
- `−` The market actor is called on every strategic turn; its latency must be measured.
- Open: whether a 30 s validity leaves enough time after a pod crash (measured in the chaos experiment).
